"""Provedor do Narrador pelo OpenCode (ADR-081): ``opencode serve`` mantido pelo serviço, por HTTP.

**Servidor** (``OpenCodeServer``): ``opencode serve --pure --hostname 127.0.0.1 --port <livre>``,
numa pasta temporária vazia, com senha aleatória por execução (``OPENCODE_SERVER_PASSWORD``; o
servidor sem senha aceitaria qualquer processo local) e a configuração do Henduran só no ambiente
do filho (``OPENCODE_CONFIG_CONTENT``), sem tocar na configuração global do usuário:

- agente ``henduran`` com **todas as permissões negadas** (``"*": "deny"``), exceto a ferramenta
  interna ``StructuredOutput``, que só registra a resposta em JSON quando há esquema;
- ``--pure``: sem plugins externos; ``OPENCODE_DISABLE_CLAUDE_CODE=1``: sem ler ``CLAUDE.md`` e
  skills do Claude Code; sem atualização automática nem compartilhamento.

Em cada mensagem, de novo: a sessão nasce com a regra ``"*": "deny"`` e o corpo leva
``tools`` com **todas** as ferramentas conhecidas desligadas (``/experimental/tool/ids``). A
sessão é apagada no fim de cada chamada (não fica na lista de sessões do usuário).

**Chamada:** ``POST /session`` → (``stream_chat``) ``GET /event`` (SSE) e
``POST /session/{id}/prompt_async``, até ``session.idle``; (``complete``) ``POST
/session/{id}/message``, que responde quando termina, com ``format`` ``json_schema`` quando há
esquema. O sistema do motor vai no campo ``system`` da mensagem; o resto, serializado com os papéis.

Formato real dos eventos (OpenCode 1.19.6; ``data: {"type": ..., "properties": {...}}``):
``server.connected``; ``message.updated`` (``info.role`` ``user``/``assistant``, com ``tokens`` e
``error`` no fim); ``message.part.updated`` (``part.type`` ``text``, ``reasoning``, ``step-start``,
``step-finish``, ``tool``); ``message.part.delta`` (``messageID``, ``partID``, ``field: "text"``,
``delta``) — só os de partes ``text`` da resposta viram fragmentos (os de ``reasoning`` não);
``session.error`` (``error.name``: ``ProviderAuthError``, ``APIError`` com ``statusCode``,
``MessageAbortedError``...); ``session.status`` e ``session.idle`` no fim; ``server.heartbeat``.
As saídas gravadas ficam em ``tests/fixtures/cli/``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import secrets
import subprocess
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx

from henduran.providers.base import ChatMessage, NarratorProvider, ProviderUnavailable
from henduran.providers.cli_common import (
    CODE_ERROR,
    CODE_NOT_FOUND,
    CODE_NOT_LOGGED_IN,
    CODE_OUTDATED,
    CODE_QUOTA,
    CODE_TIMEOUT,
    NEUTRAL_SYSTEM,
    SPAWN_FLAGS,
    Popen,
    WorkDir,
    child_env,
    kill_tree,
    parse_version,
    race,
    record_usage,
    resolve_binary,
    run_quick,
    serialize_messages,
    version_text,
)

log = logging.getLogger("henduran.providers.cli")

BIN_ENV = "HENDURAN_OPENCODE_BIN"
MIN_VERSION = (1, 19, 0)
HOST = "127.0.0.1"
USERNAME = "opencode"
AGENT = "henduran"
READY_TIMEOUT_S = 60.0
STREAM_TIMEOUT_S = 600.0
COMPLETE_TIMEOUT_S = 300.0
CLEANUP_TIMEOUT_S = 5.0
AGENT_PROMPT = "Siga somente as instruções de sistema que acompanham cada mensagem."
# Ferramentas embutidas do OpenCode 1.19.6 (recuo se ``/experimental/tool/ids`` não responder).
KNOWN_TOOLS = ("invalid", "question", "bash", "read", "glob", "grep", "edit", "write", "task", "webfetch",
               "todowrite", "websearch", "skill", "apply_patch", "patch", "list", "lsp", "todoread")
DENY_ALL = [{"permission": "*", "pattern": "*", "action": "deny"}]
STRUCTURED_TOOL = "StructuredOutput"

MESSAGES = {
    CODE_NOT_FOUND: "O OpenCode (opencode.exe) não foi encontrado. Instale o OpenCode ou indique o executável "
                    f"em {BIN_ENV}.",
    CODE_NOT_LOGGED_IN: "O OpenCode não tem login no provedor de IA escolhido. Abra um terminal e rode "
                        "opencode auth login.",
    CODE_QUOTA: "A cota do provedor do OpenCode acabou por agora. Tente de novo mais tarde.",
    CODE_TIMEOUT: "O OpenCode demorou demais para responder. Tente de novo.",
}


def server_config() -> dict[str, Any]:
    """Configuração do Henduran para o ``opencode serve`` (só no ambiente do filho)."""
    return {
        "$schema": "https://opencode.ai/config.json",
        "autoupdate": False,
        "share": "disabled",
        "agent": {
            AGENT: {
                "mode": "primary",
                "description": "Narrador do Henduran, sem ferramentas.",
                "prompt": AGENT_PROMPT,
                "permission": {"*": "deny", STRUCTURED_TOOL: "allow"},
            },
        },
    }


def server_env(password: str) -> dict[str, str]:
    return child_env({
        "OPENCODE_CONFIG_CONTENT": json.dumps(server_config()),
        "OPENCODE_SERVER_USERNAME": USERNAME,
        "OPENCODE_SERVER_PASSWORD": password,
        "OPENCODE_DISABLE_CLAUDE_CODE": "1",
        "OPENCODE_DISABLE_AUTOUPDATE": "1",
        "OPENCODE_DISABLE_LSP_DOWNLOAD": "1",
    })


def split_model(model: str | None) -> dict[str, str] | None:
    """``provedor/modelo`` → ``{"providerID", "modelID"}`` (o modelo pode ter outras barras)."""
    if not model or "/" not in model:
        return None
    provider, _, model_id = model.partition("/")
    return {"providerID": provider, "modelID": model_id} if provider and model_id else None


def classify_error(error: Any) -> ProviderUnavailable | None:
    """O ``error`` de uma mensagem do OpenCode, classificado (``None`` para cancelamento e JSON)."""
    if not isinstance(error, dict):
        return None
    name = error.get("name")
    data = error.get("data") if isinstance(error.get("data"), dict) else {}
    message = str(data.get("message") or name or "erro desconhecido")
    if name in ("MessageAbortedError", "StructuredOutputError"):
        return None
    if name == "ProviderAuthError":
        return ProviderUnavailable(MESSAGES[CODE_NOT_LOGGED_IN], CODE_NOT_LOGGED_IN)
    status = data.get("statusCode")
    if status in (401, 403):
        return ProviderUnavailable(MESSAGES[CODE_NOT_LOGGED_IN], CODE_NOT_LOGGED_IN)
    if status == 429:
        return ProviderUnavailable(MESSAGES[CODE_QUOTA], CODE_QUOTA)
    return ProviderUnavailable(f"O OpenCode falhou: {message[:300]}", CODE_ERROR)


def message_usage(info: dict[str, Any]) -> tuple[int | None, int | None]:
    tokens = info.get("tokens") if isinstance(info, dict) else None
    if not isinstance(tokens, dict):
        return None, None
    cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}
    try:
        prompt = int(tokens.get("input") or 0) + int(cache.get("read") or 0) + int(cache.get("write") or 0)
        completion = int(tokens.get("output") or 0) + int(tokens.get("reasoning") or 0)
    except (TypeError, ValueError):
        return None, None
    if prompt == 0 and completion == 0:
        return None, None
    return prompt, completion


def text_of(parts: Any) -> str:
    return "".join(p.get("text", "") for p in parts or [] if isinstance(p, dict) and p.get("type") == "text"
                   and isinstance(p.get("text"), str))


class EventStream:
    """Junta os eventos de uma sessão: fragmentos de texto da resposta, erro e fim."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.assistant_ids: set[str] = set()
        self.text_parts: set[str] = set()
        self.other_parts: set[str] = set()
        self.pending: dict[str, list[str]] = {}
        self.error: Any = None
        self.idle = False
        self.connected = False

    def feed(self, data: str) -> list[str]:
        """Os fragmentos de texto liberados por este evento (``data`` sem o prefixo ``data:``)."""
        try:
            event = json.loads(data)
        except ValueError:
            return []
        if not isinstance(event, dict):
            return []
        kind = event.get("type")
        props = event.get("properties") if isinstance(event.get("properties"), dict) else {}
        if kind == "server.connected":
            self.connected = True
            return []
        if props.get("sessionID") != self.session_id:
            return []
        if kind == "message.updated":
            info = props.get("info") or {}
            if info.get("role") == "assistant" and info.get("id"):
                self.assistant_ids.add(info["id"])
            return []
        if kind == "message.part.updated":
            part = props.get("part") or {}
            pid = part.get("id")
            if not pid:
                return []
            if part.get("type") == "text" and part.get("messageID") in self.assistant_ids:
                self.text_parts.add(pid)
                return self.pending.pop(pid, [])
            if part.get("type") == "text" and part.get("messageID") not in self.assistant_ids:
                # Parte de texto de mensagem ainda desconhecida: decide quando a mensagem aparecer.
                return []
            self.other_parts.add(pid)
            self.pending.pop(pid, None)
            return []
        if kind == "message.part.delta":
            pid = props.get("partID")
            delta = props.get("delta")
            if props.get("field") != "text" or not isinstance(delta, str) or not delta or not pid:
                return []
            if pid in self.text_parts:
                return [delta]
            if pid not in self.other_parts:
                self.pending.setdefault(pid, []).append(delta)
            return []
        if kind == "session.error":
            self.error = props.get("error")
            return []
        if kind == "session.idle" or (kind == "session.status" and (props.get("status") or {}).get("type") == "idle"):
            self.idle = True
        return []


@dataclass(frozen=True)
class Endpoint:
    base_url: str
    password: str


class OpenCodeServer:
    """O ``opencode serve`` do Henduran: iniciado na primeira chamada, parado com o serviço."""

    def __init__(self, command: list[str] | None = None, *, popen: Popen = subprocess.Popen,
                 ready_timeout: float = READY_TIMEOUT_S, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._command = command
        self._popen = popen
        self.ready_timeout = ready_timeout
        self._transport = transport
        self.process: subprocess.Popen | None = None
        self.work: WorkDir | None = None
        self.endpoint: Endpoint | None = None
        self.version: tuple[int, ...] | None = None
        self._lock = asyncio.Lock()

    def command(self) -> list[str]:
        if self._command is not None:
            return list(self._command)
        binary = resolve_binary("opencode", BIN_ENV)
        if binary is None:
            raise ProviderUnavailable(MESSAGES[CODE_NOT_FOUND], CODE_NOT_FOUND)
        return [binary]

    async def check_version(self) -> tuple[int, ...]:
        if self.version is not None:
            return self.version
        try:
            done = await asyncio.to_thread(run_quick, [*self.command(), "--version"], timeout=30.0)
        except FileNotFoundError as exc:
            raise ProviderUnavailable(MESSAGES[CODE_NOT_FOUND], CODE_NOT_FOUND) from exc
        except ProviderUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderUnavailable(f"Não foi possível consultar a versão do OpenCode ({exc.__class__.__name__}).",
                                      CODE_ERROR) from exc
        version = parse_version(done.stdout.decode("utf-8", "replace"))
        if version is None:
            raise ProviderUnavailable("Não foi possível ler a versão do OpenCode.", CODE_ERROR)
        if version < MIN_VERSION:
            raise ProviderUnavailable(
                f"O OpenCode {version_text(version)} é antigo demais; o Henduran precisa da versão "
                f"{version_text(MIN_VERSION)} ou mais nova (atualize com opencode upgrade).",
                CODE_OUTDATED,
            )
        self.version = version
        return version

    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None and self.endpoint is not None

    async def ensure(self) -> Endpoint:
        async with self._lock:
            if self.running():
                assert self.endpoint is not None
                return self.endpoint
            self.stop_now()
            await self.check_version()
            return await self._start()

    async def _start(self) -> Endpoint:
        from henduran.ai.engine import free_port, tie_to_service

        work = WorkDir(prefix="henduran-opencode-")
        port = free_port()
        password = secrets.token_urlsafe(24)
        argv = [*self.command(), "serve", "--pure", "--hostname", HOST, "--port", str(port)]
        log_path = work.inputs / "servidor.log"
        log_file = open(log_path, "wb")  # noqa: SIM115 — fica aberto enquanto o servidor viver
        try:
            proc = self._popen(argv, cwd=str(work.cwd), env=server_env(password), stdin=subprocess.DEVNULL,
                               stdout=log_file, stderr=subprocess.STDOUT, creationflags=SPAWN_FLAGS)
        except OSError as exc:
            log_file.close()
            work.remove()
            raise ProviderUnavailable(f"Não foi possível iniciar o OpenCode ({exc.__class__.__name__}).",
                                      CODE_ERROR) from exc
        finally:
            with contextlib.suppress(OSError):
                log_file.close()  # o filho tem a própria cópia do handle
        tie_to_service(proc)
        self.process, self.work = proc, work
        endpoint = Endpoint(f"http://{HOST}:{port}", password)
        deadline = time.monotonic() + self.ready_timeout
        async with httpx.AsyncClient(auth=(USERNAME, password), timeout=5.0, transport=self._transport) as client:
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                with contextlib.suppress(httpx.HTTPError):
                    resp = await client.get(f"{endpoint.base_url}/global/health")
                    if resp.status_code == 200:
                        self.endpoint = endpoint
                        log.info("OpenCode %s pronto em %s", version_text(self.version or ()), endpoint.base_url)
                        return endpoint
                await asyncio.sleep(0.25)
        tail = ""
        with contextlib.suppress(OSError):
            lines = log_path.read_text("utf-8", "replace").strip().splitlines()
            tail = lines[-1][:300] if lines else ""
        self.stop_now()
        if proc.poll() is not None:
            raise ProviderUnavailable(f"O OpenCode fechou ao iniciar o servidor: {tail or 'sem detalhes'}", CODE_ERROR)
        raise ProviderUnavailable("O servidor do OpenCode não ficou pronto a tempo.", CODE_TIMEOUT)

    def stop_now(self) -> None:
        proc, self.process = self.process, None
        work, self.work = self.work, None
        self.endpoint = None
        if proc is not None:
            kill_tree(proc)
        if work is not None:
            work.remove()

    async def stop(self) -> None:
        async with self._lock:
            await asyncio.to_thread(self.stop_now)


class OpenCodeProvider(NarratorProvider):
    """Narrador pelo ``opencode serve``. ``model`` e ``agent_model`` no formato ``provedor/modelo``."""

    name = "cli-opencode"

    def __init__(
        self,
        *,
        model: str | None = None,
        agent_model: str | None = None,
        server: OpenCodeServer | Any | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        stream_timeout: float = STREAM_TIMEOUT_S,
        complete_timeout: float = COMPLETE_TIMEOUT_S,
    ) -> None:
        self.model = (model or "").strip() or None
        self.agent_model = (agent_model or "").strip() or self.model
        self.server = server if server is not None else OpenCodeServer()
        self._transport = transport
        self.stream_timeout = stream_timeout
        self.complete_timeout = complete_timeout
        self._tools: dict[str, bool] | None = None
        self.last_usage: dict | None = None

    @property
    def label(self) -> str:
        return f"OpenCode · {self.model or 'modelo padrão'}"

    def _client(self, endpoint: Endpoint, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=endpoint.base_url, auth=(USERNAME, endpoint.password),
                                 timeout=httpx.Timeout(timeout, connect=10.0), transport=self._transport)

    async def _endpoint(self) -> Endpoint:
        for model in (self.model, self.agent_model):
            if model and split_model(model) is None:
                raise ProviderUnavailable(
                    f"O modelo do OpenCode deve estar no formato provedor/modelo; recebido {model!r}.", CODE_ERROR)
        return await self.server.ensure()

    async def _tool_map(self, client: httpx.AsyncClient) -> dict[str, bool]:
        if self._tools is None:
            ids: list[str] = list(KNOWN_TOOLS)
            with contextlib.suppress(httpx.HTTPError, ValueError):
                resp = await client.get("/experimental/tool/ids")
                if resp.status_code == 200 and isinstance(resp.json(), list):
                    ids = list(dict.fromkeys([*ids, *(str(t) for t in resp.json())]))
            self._tools = {tool: False for tool in ids if tool != STRUCTURED_TOOL}
        return dict(self._tools)

    async def _body(self, client: httpx.AsyncClient, messages: list[ChatMessage], model: str | None) -> dict:
        system, prompt = serialize_messages(messages)
        body: dict[str, Any] = {
            "agent": AGENT,
            "system": system or NEUTRAL_SYSTEM,
            "tools": await self._tool_map(client),
            "parts": [{"type": "text", "text": prompt}],
        }
        chosen = split_model(model)
        if chosen is not None:
            body["model"] = chosen
        return body

    @staticmethod
    async def _check(resp: httpx.Response, what: str) -> None:
        if resp.status_code >= 400:
            body = (await resp.aread()).decode("utf-8", "replace")
            if resp.status_code == 401:
                raise ProviderUnavailable("O servidor do OpenCode recusou a senha do Henduran.", CODE_ERROR)
            raise ProviderUnavailable(f"O OpenCode recusou {what} ({resp.status_code}): {body[:300]}", CODE_ERROR)

    async def _new_session(self, client: httpx.AsyncClient) -> str:
        resp = await client.post("/session", json={"title": "Henduran", "permission": DENY_ALL})
        await self._check(resp, "a nova sessão")
        sid = resp.json().get("id")
        if not isinstance(sid, str):
            raise ProviderUnavailable("Resposta inesperada do OpenCode ao criar a sessão.", CODE_ERROR)
        return sid

    async def _cleanup(self, client: httpx.AsyncClient, sid: str, *, abort: bool) -> None:
        """Interrompe (se preciso) e apaga a sessão; melhor esforço, mesmo durante um cancelamento."""

        async def work() -> None:
            if abort:
                with contextlib.suppress(httpx.HTTPError):
                    await client.post(f"/session/{sid}/abort")
            with contextlib.suppress(httpx.HTTPError):
                await client.delete(f"/session/{sid}")

        with contextlib.suppress(Exception, asyncio.CancelledError):
            await asyncio.wait_for(asyncio.shield(asyncio.ensure_future(work())), CLEANUP_TIMEOUT_S)

    async def _final(self, client: httpx.AsyncClient, sid: str) -> dict[str, Any] | None:
        resp = await client.get(f"/session/{sid}/message")
        await self._check(resp, "a leitura da resposta")
        data = resp.json()
        items = data if isinstance(data, list) else []
        answers = [m for m in items if isinstance(m, dict) and (m.get("info") or {}).get("role") == "assistant"]
        return answers[-1] if answers else None

    def _measure(self, kind: str, started: float, info: dict[str, Any] | None) -> None:
        prompt, completion = message_usage(info or {})
        self.last_usage = None if prompt is None else {"prompt_tokens": prompt, "completion_tokens": completion}
        log.info("%s: %s em %.2f s, tokens de entrada %s e de saída %s", self.name, kind, time.monotonic() - started,
                 prompt if prompt is not None else "?", completion if completion is not None else "?")

    # -------------------------------------------------------------- streaming
    async def stream_chat(
        self,
        messages: list[ChatMessage],
        *,
        cancel: asyncio.Event | None = None,
    ) -> AsyncIterator[str]:
        if cancel is not None and cancel.is_set():
            return
        endpoint = await self._endpoint()
        started = time.monotonic()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.stream_timeout
        info: dict[str, Any] | None = None
        async with self._client(endpoint, self.stream_timeout) as client:
            sid = await _http(self._new_session(client))
            finished = False
            try:
                body = await self._body(client, messages, self.model)
                state = EventStream(sid)
                emitted = False
                async with client.stream("GET", "/event", timeout=httpx.Timeout(None, connect=10.0)) as events:
                    await self._check(events, "a assinatura de eventos")
                    lines = events.aiter_lines().__aiter__()
                    posted = False
                    while not state.idle:
                        if cancel is not None and cancel.is_set():
                            return
                        kind, line = await _http(race(_next(lines), cancel, deadline))
                        if kind == "cancel":
                            return
                        if kind == "timeout":
                            raise ProviderUnavailable(MESSAGES[CODE_TIMEOUT], CODE_TIMEOUT)
                        if line is _END:
                            break
                        if not line.startswith("data:"):
                            continue
                        pieces = state.feed(line[5:].strip())
                        if state.connected and not posted:
                            posted = True
                            resp = await _http(client.post(f"/session/{sid}/prompt_async", json=body))
                            await self._check(resp, "a mensagem")
                        for piece in pieces:
                            if cancel is not None and cancel.is_set():
                                return
                            emitted = True
                            yield piece
                if not state.idle:
                    raise ProviderUnavailable("O OpenCode fechou a conexão de eventos antes do fim da resposta.",
                                              CODE_ERROR)
                final = await _http(self._final(client, sid))
                info = (final or {}).get("info")
                problem = classify_error((info or {}).get("error")) or classify_error(state.error)
                if problem is not None:
                    raise problem
                finished = True
                if not emitted and final is not None:
                    text = text_of(final.get("parts"))
                    if text:
                        yield text
            except httpx.HTTPError as exc:
                raise ProviderUnavailable(f"Não foi possível falar com o OpenCode ({exc.__class__.__name__}).",
                                          CODE_ERROR) from exc
            finally:
                await self._cleanup(client, sid, abort=not finished)
                self._measure("Narrador (streaming)", started, info)

    # -------------------------------------------------------------- resposta completa
    async def complete(self, messages: list[ChatMessage], *, json_schema: dict | None = None) -> str:
        record_usage(None, None)
        endpoint = await self._endpoint()
        started = time.monotonic()
        info: dict[str, Any] | None = None
        async with self._client(endpoint, self.complete_timeout) as client:
            sid = await _http(self._new_session(client))
            finished = False
            try:
                body = await self._body(client, messages, self.agent_model)
                if json_schema:
                    body["format"] = {"type": "json_schema", "schema": json_schema}
                try:
                    resp = await client.post(f"/session/{sid}/message", json=body)
                except httpx.TimeoutException as exc:
                    raise ProviderUnavailable(MESSAGES[CODE_TIMEOUT], CODE_TIMEOUT) from exc
                except httpx.HTTPError as exc:
                    raise ProviderUnavailable(f"Não foi possível falar com o OpenCode ({exc.__class__.__name__}).",
                                              CODE_ERROR) from exc
                await self._check(resp, "a mensagem")
                data = resp.json()
                info = data.get("info") if isinstance(data, dict) else None
                problem = classify_error((info or {}).get("error"))
                if problem is not None:
                    raise problem
                finished = True
                structured = (info or {}).get("structured")
                text = json.dumps(structured, ensure_ascii=False) if structured is not None else text_of(data.get("parts"))
            finally:
                await self._cleanup(client, sid, abort=not finished)
                self._measure("resposta completa", started, info)
        usage = self.last_usage or {}
        record_usage(usage.get("prompt_tokens"), usage.get("completion_tokens"))
        return text.strip()

    # -------------------------------------------------------------- estado
    async def health(self) -> dict:
        out: dict[str, Any] = {"name": self.name, "label": self.label, "model": self.model,
                               "agent_model": self.agent_model}
        try:
            endpoint = getattr(self.server, "endpoint", None)
            if isinstance(self.server, OpenCodeServer):
                version = await self.server.check_version()
                out["version"] = version_text(version)
                out["server"] = "running" if self.server.running() else "stopped"
                endpoint = self.server.endpoint if self.server.running() else None
            await self._check_login(endpoint)
        except ProviderUnavailable as exc:
            out.update(ready=False, code=exc.code, message=str(exc))
            return out
        out["ready"] = True
        return out

    async def _check_login(self, endpoint: Endpoint | None) -> None:
        """Com o servidor no ar, confere se o provedor do modelo escolhido tem login (``/provider``)."""
        chosen = split_model(self.model)
        if endpoint is None or chosen is None:
            return
        try:
            async with self._client(endpoint, 10.0) as client:
                resp = await client.get("/provider")
            connected = resp.json().get("connected") if resp.status_code == 200 else None
        except (httpx.HTTPError, ValueError, AttributeError):
            return
        if isinstance(connected, list) and chosen["providerID"] not in connected:
            raise ProviderUnavailable(MESSAGES[CODE_NOT_LOGGED_IN], CODE_NOT_LOGGED_IN)

    async def list_models(self) -> list[str]:
        """Os modelos dos provedores com login no OpenCode, como ``provedor/modelo``."""
        try:
            endpoint = await self._endpoint()
            async with self._client(endpoint, 30.0) as client:
                resp = await client.get("/config/providers")
                data = resp.json() if resp.status_code == 200 else {}
        except (ProviderUnavailable, httpx.HTTPError, ValueError):
            return [m for m in (self.model, self.agent_model) if m]
        out: list[str] = []
        for provider in data.get("providers", []) if isinstance(data, dict) else []:
            pid = provider.get("id") if isinstance(provider, dict) else None
            for model_id in (provider.get("models") or {}) if pid else []:
                out.append(f"{pid}/{model_id}")
        return out

    async def aclose(self) -> None:
        if isinstance(self.server, OpenCodeServer):
            await self.server.stop()

    def stop_now(self) -> None:
        if isinstance(self.server, OpenCodeServer):
            self.server.stop_now()


_END = object()


async def _http(aw: Any) -> Any:
    """Erros de rede com o servidor do OpenCode viram ``ProviderUnavailable``."""
    try:
        return await aw
    except httpx.TimeoutException as exc:
        raise ProviderUnavailable(MESSAGES[CODE_TIMEOUT], CODE_TIMEOUT) from exc
    except httpx.HTTPError as exc:
        raise ProviderUnavailable(f"Não foi possível falar com o OpenCode ({exc.__class__.__name__}).",
                                  CODE_ERROR) from exc


async def _next(lines: Any) -> Any:
    try:
        return await lines.__anext__()
    except StopAsyncIteration:
        return _END


__all__ = [
    "AGENT", "Endpoint", "EventStream", "OpenCodeProvider", "OpenCodeServer", "classify_error", "server_config",
    "split_model",
]
