"""Provedor do Narrador pelo Claude Code CLI (``claude -p``), ADR-081.

Um processo por chamada, numa pasta temporária vazia, **sem nenhuma ferramenta**:

- ``--tools ""`` (nenhuma ferramenta embutida), ``--strict-mcp-config`` sem ``--mcp-config``
  (nenhum servidor MCP), ``--setting-sources ""`` (nenhum arquivo de configuração do usuário, do
  projeto ou local), ``--safe-mode`` (sem CLAUDE.md, skills, plugins instalados, hooks, comandos e
  agentes próprios), ``--disable-slash-commands`` e ``--no-session-persistence``.
- ``--bare`` **não** é usado: nesse modo o CLI só aceita ``ANTHROPIC_API_KEY`` e ignora o login
  da assinatura (OAuth), que é o motivo do ADR-081. ``--safe-mode`` cobre o mesmo isolamento.
- As mensagens de sistema do motor vão por ``--system-prompt-file`` (arquivo fora da pasta de
  trabalho) e o resto, serializado com os papéis, pela stdin.
- ``stream_chat``: ``--output-format stream-json --include-partial-messages --verbose``; só os
  ``text_delta`` dos eventos ``stream_event`` viram fragmentos.
- ``complete``: com ``json_schema``, ``--json-schema`` (o CLI usa a ferramenta interna
  ``StructuredOutput``, que só registra a resposta); devolve ``structured_output`` em JSON, ou o
  ``result`` em texto.

Formato real da saída (Claude Code 2.1.332, ``stream-json``; uma linha JSON por evento):
``{"type":"system","subtype":"init","tools":[],"mcp_servers":[],...}``, depois
``{"type":"stream_event","event":{"type":"content_block_delta","delta":{"type":"text_delta","text":"ok"}}}``
(e ``message_start``/``content_block_start``/``message_delta``/``message_stop``), a mensagem
completa ``{"type":"assistant","message":{...},"error":"authentication_failed"?}``,
``{"type":"rate_limit_event","rate_limit_info":{"status":"allowed|allowed_warning|rejected",...}}`` e
por fim ``{"type":"result","subtype":"success","is_error":false,"result":"ok","usage":{...},
"structured_output":{...}?}``. As saídas gravadas ficam em ``tests/fixtures/cli/``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

from henduran.providers.base import ChatMessage, NarratorProvider, ProviderUnavailable
from henduran.providers.cli_common import (
    CODE_ERROR,
    CODE_NOT_FOUND,
    CODE_NOT_LOGGED_IN,
    CODE_OUTDATED,
    CODE_QUOTA,
    CODE_TIMEOUT,
    NEUTRAL_SYSTEM,
    CliProcess,
    Popen,
    WorkDir,
    parse_version,
    record_usage,
    resolve_binary,
    run_quick,
    serialize_messages,
    version_text,
)

log = logging.getLogger("henduran.providers.cli")

BIN_ENV = "HENDURAN_CLAUDE_BIN"
MIN_VERSION = (2, 1, 0)
STREAM_TIMEOUT_S = 600.0
COMPLETE_TIMEOUT_S = 300.0
LOGIN_CACHE_S = 60.0

# Opções fixas: nenhuma ferramenta, nenhum MCP, nenhuma configuração do usuário, nada gravado.
SAFE_FLAGS = [
    "-p",
    "--safe-mode",
    "--tools", "",
    "--strict-mcp-config",
    "--setting-sources", "",
    "--disable-slash-commands",
    "--no-session-persistence",
    "--output-format", "stream-json",
    "--verbose",
]

MESSAGES = {
    CODE_NOT_FOUND: "O Claude CLI (claude.exe) não foi encontrado. Instale o Claude Code ou indique o executável "
                    f"em {BIN_ENV}.",
    CODE_NOT_LOGGED_IN: "O Claude CLI não está logado. Abra um terminal, rode claude e faça o login.",
    CODE_QUOTA: "A cota do Claude CLI acabou por agora. Tente de novo mais tarde.",
    CODE_TIMEOUT: "O Claude CLI demorou demais para responder. Tente de novo.",
}


class ClaudeStreamParser:
    """Lê as linhas ``stream-json`` do ``claude -p`` (ver o formato no início do módulo)."""

    def __init__(self) -> None:
        self.result: dict[str, Any] | None = None
        self.assistant_error: str | None = None
        self.rate_limited = False
        self.saw_delta = False

    def feed(self, line: str) -> str | None:
        """O fragmento de texto desta linha, se houver."""
        line = line.strip()
        if not line.startswith("{"):
            return None
        try:
            obj = json.loads(line)
        except ValueError:
            return None
        if not isinstance(obj, dict):
            return None
        kind = obj.get("type")
        if kind == "stream_event":
            event = obj.get("event") or {}
            if obj.get("parent_tool_use_id") is None and event.get("type") == "content_block_delta":
                delta = event.get("delta") or {}
                if delta.get("type") == "text_delta" and isinstance(delta.get("text"), str) and delta["text"]:
                    self.saw_delta = True
                    return delta["text"]
        elif kind == "assistant":
            if isinstance(obj.get("error"), str):
                self.assistant_error = obj["error"]
        elif kind == "rate_limit_event":
            info = obj.get("rate_limit_info") or {}
            if info.get("status") == "rejected":
                self.rate_limited = True
        elif kind == "result":
            self.result = obj
        return None

    # -------------------------------------------------------------- resultado
    def problem(self) -> ProviderUnavailable | None:
        """O erro informado pelo CLI, já classificado, ou ``None``."""
        result = self.result or {}
        text = str(result.get("result") or "")
        status = result.get("api_error_status")
        error = (self.assistant_error or "").lower()
        if error == "authentication_failed" or "not logged in" in text.lower() or status in (401, 403):
            return ProviderUnavailable(MESSAGES[CODE_NOT_LOGGED_IN], CODE_NOT_LOGGED_IN)
        if error in ("rate_limit", "billing_error") or status == 429 or (self.rate_limited and result.get("is_error")):
            return ProviderUnavailable(MESSAGES[CODE_QUOTA], CODE_QUOTA)
        if result.get("is_error") or error:
            detail = text.strip() or error or "erro desconhecido"
            return ProviderUnavailable(f"O Claude CLI falhou: {detail[:300]}", CODE_ERROR)
        return None

    def usage(self) -> tuple[int | None, int | None]:
        usage = (self.result or {}).get("usage") or {}
        if not isinstance(usage, dict):
            return None, None
        try:
            prompt = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                          "cache_read_input_tokens"))
            completion = int(usage.get("output_tokens") or 0)
        except (TypeError, ValueError):
            return None, None
        if "input_tokens" not in usage or "output_tokens" not in usage:
            return None, None
        return prompt, completion

    def final_text(self) -> str:
        result = self.result or {}
        structured = result.get("structured_output")
        if structured is not None:
            return json.dumps(structured, ensure_ascii=False)
        text = result.get("result")
        return text if isinstance(text, str) else ""


class ClaudeCliProvider(NarratorProvider):
    """Narrador pelo ``claude -p``. ``model`` vale para o Narrador; ``agent_model`` para ``complete``.

    ``command`` substitui o executável (testes: um script que imita o CLI); ``popen`` também.
    """

    name = "cli-claude"

    def __init__(
        self,
        *,
        model: str | None = None,
        agent_model: str | None = None,
        command: list[str] | None = None,
        popen: Popen | None = None,
        stream_timeout: float = STREAM_TIMEOUT_S,
        complete_timeout: float = COMPLETE_TIMEOUT_S,
    ) -> None:
        self.model = (model or "").strip() or None
        self.agent_model = (agent_model or "").strip() or self.model
        self._command = command
        self._popen = popen
        self.stream_timeout = stream_timeout
        self.complete_timeout = complete_timeout
        self._version: tuple[int, ...] | None = None
        self._login: tuple[float, bool | None] | None = None
        self.last_usage: dict | None = None

    @property
    def label(self) -> str:
        return f"Claude Code · {self.model or 'modelo padrão'}"

    # -------------------------------------------------------------- preparação
    def command(self) -> list[str]:
        if self._command is not None:
            return list(self._command)
        binary = resolve_binary("claude", BIN_ENV)
        if binary is None:
            raise ProviderUnavailable(MESSAGES[CODE_NOT_FOUND], CODE_NOT_FOUND)
        return [binary]

    async def _ensure_version(self) -> tuple[int, ...]:
        if self._version is not None:
            return self._version
        argv = [*self.command(), "--version"]
        try:
            done = await asyncio.to_thread(run_quick, argv, timeout=30.0)
        except FileNotFoundError as exc:
            raise ProviderUnavailable(MESSAGES[CODE_NOT_FOUND], CODE_NOT_FOUND) from exc
        except Exception as exc:  # noqa: BLE001 — tempo esgotado ou falha ao iniciar
            raise ProviderUnavailable(f"Não foi possível consultar a versão do Claude CLI ({exc.__class__.__name__}).",
                                      CODE_ERROR) from exc
        version = parse_version(done.stdout.decode("utf-8", "replace"))
        if version is None:
            raise ProviderUnavailable("Não foi possível ler a versão do Claude CLI.", CODE_ERROR)
        if version < MIN_VERSION:
            raise ProviderUnavailable(
                f"O Claude CLI {version_text(version)} é antigo demais; o Henduran precisa da versão "
                f"{version_text(MIN_VERSION)} ou mais nova (atualize com claude update).",
                CODE_OUTDATED,
            )
        self._version = version
        return version

    async def _logged_in(self) -> bool | None:
        """``claude auth status --json`` (não gasta cota); ``None`` se não deu para saber."""
        now = time.monotonic()
        if self._login is not None and now - self._login[0] < LOGIN_CACHE_S:
            return self._login[1]
        try:
            done = await asyncio.to_thread(run_quick, [*self.command(), "auth", "status", "--json"], timeout=30.0)
            data = json.loads(done.stdout.decode("utf-8", "replace") or "{}")
            state = data.get("loggedIn") if isinstance(data, dict) else None
            logged = state if isinstance(state, bool) else None
        except ProviderUnavailable:
            raise
        except Exception:  # noqa: BLE001 — sem resposta: não dá para afirmar nada
            logged = None
        self._login = (now, logged)
        return logged

    def argv(self, system_file: str, *, stream: bool, json_schema: dict | None, model: str | None) -> list[str]:
        argv = [*self.command(), *SAFE_FLAGS, "--system-prompt-file", system_file]
        if stream:
            argv.append("--include-partial-messages")
        if json_schema:
            argv += ["--json-schema", json.dumps(json_schema, ensure_ascii=False, separators=(",", ":"))]
        if model:
            argv += ["--model", model]
        return argv

    # -------------------------------------------------------------- chamada
    async def _run(
        self,
        messages: list[ChatMessage],
        *,
        stream: bool,
        json_schema: dict | None,
        model: str | None,
        cancel: asyncio.Event | None,
        timeout: float,
    ) -> AsyncIterator[str]:
        await self._ensure_version()
        system, prompt = serialize_messages(messages)
        work = WorkDir()
        started = time.monotonic()
        parser = ClaudeStreamParser()
        process: CliProcess | None = None
        try:
            system_file = work.write("sistema.txt", system or NEUTRAL_SYSTEM)
            argv = self.argv(str(system_file), stream=stream, json_schema=json_schema, model=model)
            kwargs = {"popen": self._popen} if self._popen is not None else {}
            process = CliProcess(argv, cwd=work.cwd, stdin_text=prompt, **kwargs)
            deadline = asyncio.get_running_loop().time() + timeout
            async for line in process.lines(cancel, deadline):
                piece = parser.feed(line)
                if piece and stream:
                    yield piece
            if process.outcome == "cancel":
                return
            if process.outcome == "timeout":
                raise ProviderUnavailable(MESSAGES[CODE_TIMEOUT], CODE_TIMEOUT)
            problem = parser.problem()
            if problem is not None:
                raise problem
            if parser.result is None:
                code = await process.wait()
                detail = process.stderr.strip().splitlines()[-1:] or [f"código de saída {code}"]
                raise ProviderUnavailable(f"O Claude CLI terminou sem resposta: {detail[0][:300]}", CODE_ERROR)
            if not stream:
                yield parser.final_text()
        finally:
            if process is not None:
                process.close()
            work.remove()
            prompt_tokens, completion_tokens = parser.usage()
            self.last_usage = (None if prompt_tokens is None else
                               {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens})
            log.info(
                "%s: %s em %.2f s, tokens de entrada %s e de saída %s",
                self.name, "Narrador (streaming)" if stream else "resposta completa",
                time.monotonic() - started, prompt_tokens if prompt_tokens is not None else "?",
                completion_tokens if completion_tokens is not None else "?",
            )

    async def stream_chat(
        self,
        messages: list[ChatMessage],
        *,
        cancel: asyncio.Event | None = None,
    ) -> AsyncIterator[str]:
        if cancel is not None and cancel.is_set():
            return
        gen = self._run(messages, stream=True, json_schema=None, model=self.model, cancel=cancel,
                        timeout=self.stream_timeout)
        try:
            async for piece in gen:
                if cancel is not None and cancel.is_set():
                    return
                yield piece
        finally:
            await gen.aclose()

    async def complete(self, messages: list[ChatMessage], *, json_schema: dict | None = None) -> str:
        record_usage(None, None)
        out: list[str] = []
        gen = self._run(messages, stream=False, json_schema=json_schema, model=self.agent_model, cancel=None,
                        timeout=self.complete_timeout)
        try:
            async for text in gen:
                out.append(text)
        finally:
            await gen.aclose()
        usage = self.last_usage or {}
        record_usage(usage.get("prompt_tokens"), usage.get("completion_tokens"))
        return "".join(out).strip()

    # -------------------------------------------------------------- estado
    async def health(self) -> dict:
        out: dict[str, Any] = {"name": self.name, "label": self.label, "model": self.model,
                               "agent_model": self.agent_model}
        try:
            version = await self._ensure_version()
            out["version"] = version_text(version)
            logged = await self._logged_in()
            if logged is False:
                raise ProviderUnavailable(MESSAGES[CODE_NOT_LOGGED_IN], CODE_NOT_LOGGED_IN)
        except ProviderUnavailable as exc:
            out.update(ready=False, code=exc.code, message=str(exc))
            return out
        out["ready"] = True
        return out

    async def list_models(self) -> list[str]:
        models = [m for m in (self.model, self.agent_model) if m]
        return list(dict.fromkeys(models)) or ["default"]


__all__ = ["ClaudeCliProvider", "ClaudeStreamParser", "MIN_VERSION", "SAFE_FLAGS"]
