"""Provedor do Narrador pelo Codex CLI (``codex exec``), ADR-081, rodada 3.

Um processo por chamada, numa pasta temporária vazia, **sem nenhuma ferramenta**. O Codex é um
agente: sem configuração, o modelo recebe uma ferramenta de código (``exec``, que chama shell e
``apply_patch``), MCP, apps da conta (GitHub, Notion...), subagentes e imagens. O ``--sandbox
read-only`` sozinho **não basta** (ainda deixa ler arquivos fora da pasta). Por isso, em camadas:

1. **Catálogo de modelo próprio** (``-c model_catalog_json=<arquivo>``): a entrada do modelo
   escolhido, copiada do catálogo do próprio CLI (``codex debug models``), com ``shell_type =
   "disabled"`` e sem ``apply_patch_tool_type``, ``web_search_tool_type``, ``tool_mode`` (o modo
   "só código" que embrulha tudo na ferramenta ``exec``) e ``multi_agent_version``. É o que tira as
   ferramentas embutidas: os ``features`` sozinhos não desligam o ``exec`` nem o ``apply_patch``.
2. **Recursos desligados por ``-c features.<nome>=false``** (shell, unified_exec, apps, plugins,
   multiagente, imagens, navegador, uso do computador, metas, hooks, skills, memórias...),
   ``web_search = "disabled"`` e ``tools.experimental_request_user_input.enabled = false``.
   ``-c`` (e não ``--disable``) porque um nome que uma versão futura não conheça é ignorado em vez
   de derrubar a chamada; a camada 4 confere o resultado.
3. **Nada do usuário:** ``--ignore-user-config`` (nem ``~/.codex/config.toml``, nem os servidores
   MCP dele; o login continua valendo), ``--ignore-rules``, ``project_doc_max_bytes = 0`` (nenhum
   AGENTS.md), ``--ephemeral`` (nenhuma sessão gravada), ``history.persistence = "none"``,
   ``--sandbox read-only`` e ``approval_policy = "never"`` (nenhuma aprovação interativa).
4. **Conferência antes de usar** (uma vez por modelo): ``codex debug prompt-input`` com a mesma
   configuração, num ``CODEX_HOME`` vazio, mostra o que o modelo receberia **sem chamar a API**. Se
   aparecer qualquer ferramenta, o Henduran recusa (``cli_error``) em vez de mandar a Jornada.
5. **Vigia na saída:** um evento de item que não seja mensagem, raciocínio ou erro (comando,
   alteração de arquivo, MCP, busca...) encerra o processo na hora e falha a chamada.

As instruções do motor vão por ``-c model_instructions_file=<arquivo>`` (substituem as
instruções do Codex; arquivo fora da pasta de trabalho) e a conversa, serializada com os papéis,
pela stdin (``-``). As instruções de permissões, apps, colaboração e o contexto de ambiente
(pasta, shell, data) também são desligados, e o modelo recebe só o nosso sistema e a mensagem.

Formato real da saída (Codex 0.170.0, ``exec --json``; uma linha JSON por evento):
``{"type":"thread.started","thread_id":...}``, ``{"type":"turn.started"}``,
``{"type":"item.completed","item":{"id":"item_0","type":"agent_message","text":"ok"}}`` e
``{"type":"turn.completed","usage":{"input_tokens":34,"cached_input_tokens":0,
"cache_write_input_tokens":0,"output_tokens":5,"reasoning_output_tokens":0}}``. Erros:
``{"type":"error","message":"Reconnecting... 2/5 (...)"}`` (tentativas; não encerram) e
``{"type":"turn.failed","error":{"message":"unexpected status 401 Unauthorized..."}}``.
**Não há fragmentos:** a mensagem chega inteira no ``item.completed`` e vira um único fragmento do
``stream_chat`` (a leitura por trechos aguenta). Se uma versão futura mandar ``item.updated`` com o
texto crescendo, só a parte nova de cada evento é entregue. Com ``--output-schema``, o JSON vem no
texto da mensagem final. As saídas gravadas ficam em ``tests/fixtures/cli/``.
"""

from __future__ import annotations

import asyncio
import copy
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
    child_env,
    parse_version,
    record_usage,
    resolve_binary,
    run_quick,
    serialize_messages,
    version_text,
)

log = logging.getLogger("henduran.providers.cli")

BIN_ENV = "HENDURAN_CODEX_BIN"
# Versão em que as opções abaixo foram conferidas (a conferência antes de usar cobre as mais novas).
MIN_VERSION = (0, 170, 0)
STREAM_TIMEOUT_S = 600.0
COMPLETE_TIMEOUT_S = 300.0
LOGIN_CACHE_S = 60.0
# Atalho .cmd do npm (@openai/codex): o .exe real fica num destes lugares, conforme a versão.
NPM_EXE_GLOBS = (
    "node_modules/@openai/codex/vendor/*/codex/codex.exe",
    "node_modules/@openai/codex/node_modules/@openai/codex-win32-*/vendor/*/codex/codex.exe",
    "node_modules/@openai/codex-win32-*/vendor/*/codex/codex.exe",
)

# Recursos do Codex desligados (nomes de ``codex features list`` na 0.170.0).
DISABLED_FEATURES = (
    "shell_tool", "unified_exec", "code_mode_host", "apps", "plugins", "remote_plugin", "multi_agent",
    "multi_agent_v2", "view_image", "image_generation", "browser_use", "computer_use", "in_app_browser",
    "goals", "sleep_tool", "hooks", "skill_search", "tool_suggest", "memories",
)
SAFE_CONFIG = (
    *(f"features.{name}=false" for name in DISABLED_FEATURES),
    'web_search="disabled"',
    "tools.experimental_request_user_input.enabled=false",
    "include_permissions_instructions=false",
    "include_apps_instructions=false",
    "include_collaboration_mode_instructions=false",
    "include_environment_context=false",
    "skills.include_instructions=false",
    "project_doc_max_bytes=0",
    'approval_policy="never"',
    'history.persistence="none"',
)
# Opções fixas do ``codex exec``: saída em eventos, nada gravado, nada do usuário, só leitura.
EXEC_FLAGS = (
    "exec", "--json", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules",
    "--sandbox", "read-only", "--color", "never",
)
# Campos da entrada do catálogo que dão ferramentas ao modelo (retirados).
CATALOG_DROP = ("apply_patch_tool_type", "web_search_tool_type", "tool_mode", "multi_agent_version", "model_messages")
# Itens que podem aparecer na saída; qualquer outro é uso de ferramenta.
ALLOWED_ITEMS = ("agent_message", "reasoning", "error")

MESSAGES = {
    CODE_NOT_FOUND: "O Codex CLI (codex.exe) não foi encontrado. Instale o Codex ou indique o executável "
                    f"em {BIN_ENV}.",
    CODE_NOT_LOGGED_IN: "O Codex CLI não está logado. Abra um terminal, rode codex login e faça o login.",
    CODE_QUOTA: "A cota do Codex CLI acabou por agora. Tente de novo mais tarde.",
    CODE_TIMEOUT: "O Codex CLI demorou demais para responder. Tente de novo.",
}
UNSAFE_MESSAGE = ("Por segurança, o Henduran não usa este Codex: mesmo com tudo desligado, ele ainda oferece "
                  "ferramentas ao modelo ({tools}). Atualize o Henduran ou use outro provedor.")


def toml_string(text: str) -> str:
    """Texto como string TOML (o ``-c`` do Codex lê o valor como TOML); JSON é TOML válido aqui."""
    return json.dumps(text, ensure_ascii=False)


def safe_catalog_entry(entry: dict[str, Any], slug: str) -> dict[str, Any]:
    """A entrada do catálogo do Codex para ``slug``, sem nada que dê ferramentas ao modelo."""
    out = copy.deepcopy(entry)
    for key in CATALOG_DROP:
        out.pop(key, None)
    out.update(
        slug=slug,
        visibility="list",
        shell_type="disabled",
        experimental_supported_tools=[],
        supports_search_tool=False,
        include_skills_usage_instructions=False,
        include_plugin_usage_instructions=False,
        include_apps_usage_instructions=False,
        base_instructions=NEUTRAL_SYSTEM,
    )
    return out


def listed_models(catalog: list[dict[str, Any]]) -> list[str]:
    """Modelos que o Codex mostra para a conta (``visibility = "list"``), na ordem de prioridade dele."""
    listed = [m for m in catalog if isinstance(m, dict) and m.get("visibility") == "list" and m.get("slug")]
    listed.sort(key=lambda m: m.get("priority") if isinstance(m.get("priority"), int) else 999)
    return [str(m["slug"]) for m in listed]


def parse_catalog(text: str) -> list[dict[str, Any]] | None:
    try:
        data = json.loads(text or "")
    except ValueError:
        return None
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, list):
        return None
    return [m for m in models if isinstance(m, dict) and isinstance(m.get("slug"), str)]


def prompt_tools(items: Any) -> list[str]:
    """Nomes das ferramentas que o modelo receberia, a partir de ``codex debug prompt-input``."""
    names: list[str] = []

    def walk(tools: Any) -> None:
        for tool in tools if isinstance(tools, list) else []:
            if not isinstance(tool, dict):
                continue
            inner = tool.get("tools")
            if isinstance(inner, list) and inner:
                walk(inner)
            else:
                names.append(str(tool.get("name") or (tool.get("function") or {}).get("name") or tool.get("type")))

    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and "tools" in item:
            walk(item.get("tools"))
    return names


def parse_login(text: str) -> tuple[bool | None, str | None]:
    """``(logado, conta)`` a partir de ``codex login status`` (nunca guarda e-mail nem chave)."""
    low = (text or "").lower()
    if "not logged in" in low:
        return False, None
    if "logged in" not in low:
        return None, None
    if "chatgpt" in low:
        return True, "conta ChatGPT"
    if "api key" in low:
        return True, "chave de API"
    return True, None


def classify(message: str) -> ProviderUnavailable:
    low = message.lower()
    if "401" in low or "unauthorized" in low or "not logged in" in low or "authentication" in low:
        return ProviderUnavailable(MESSAGES[CODE_NOT_LOGGED_IN], CODE_NOT_LOGGED_IN)
    if "429" in low or "usage limit" in low or "rate limit" in low or "quota" in low or "too many requests" in low:
        return ProviderUnavailable(MESSAGES[CODE_QUOTA], CODE_QUOTA)
    return ProviderUnavailable(f"O Codex CLI falhou: {message.strip()[:300] or 'erro desconhecido'}", CODE_ERROR)


class CodexEventParser:
    """Lê as linhas JSONL do ``codex exec --json`` (ver o formato no início do módulo)."""

    def __init__(self) -> None:
        self.usage_data: dict[str, Any] | None = None
        self.completed = False
        self.failure: str | None = None
        self.last_error: str | None = None
        self.forbidden: str | None = None
        self.messages: list[str] = []
        self._emitted: dict[str, int] = {}
        self._order: list[str] = []

    def feed(self, line: str) -> str | None:
        """O texto novo desta linha, se houver."""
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
        if kind in ("item.started", "item.updated", "item.completed"):
            item = obj.get("item") or {}
            if not isinstance(item, dict):
                return None
            item_type = item.get("type")
            if item_type not in ALLOWED_ITEMS:
                self.forbidden = str(item_type)
                return None
            if item_type == "agent_message":
                return self._text(item, final=kind == "item.completed")
        elif kind == "turn.completed":
            self.completed = True
            usage = obj.get("usage")
            self.usage_data = usage if isinstance(usage, dict) else None
        elif kind == "turn.failed":
            error = obj.get("error") or {}
            self.failure = str(error.get("message") if isinstance(error, dict) else error) or "falha sem detalhe"
        elif kind == "error":
            self.last_error = str(obj.get("message") or "")
        return None

    def _text(self, item: dict, *, final: bool) -> str | None:
        text = item.get("text")
        if not isinstance(text, str):
            return None
        key = str(item.get("id") or len(self._order))
        if key not in self._emitted:
            self._emitted[key] = 0
            self._order.append(key)
            self.messages.append("")
        index = self._order.index(key)
        sent = self._emitted[key]
        if not text.startswith(self.messages[index]):
            return None  # o texto mudou em vez de crescer: fica o que já foi entregue
        self.messages[index] = text
        piece = text[sent:]
        if not piece:
            return None
        self._emitted[key] = len(text)
        if sent == 0 and index > 0:
            piece = "\n\n" + piece
        return piece

    # -------------------------------------------------------------- resultado
    def problem(self) -> ProviderUnavailable | None:
        if self.failure is not None:
            return classify(self.failure)
        if not self.completed and self.last_error:
            return classify(self.last_error)
        return None

    def usage(self) -> tuple[int | None, int | None]:
        """Entrada = ``input_tokens`` (o cache já está dentro); saída = ``output_tokens`` (com o raciocínio)."""
        usage = self.usage_data or {}
        prompt, completion = usage.get("input_tokens"), usage.get("output_tokens")
        if isinstance(prompt, int) and isinstance(completion, int):
            return prompt, completion
        return None, None

    def final_text(self) -> str:
        return self.messages[-1] if self.messages else ""


class CodexCliProvider(NarratorProvider):
    """Narrador pelo ``codex exec``. ``model`` vale para o Narrador; ``agent_model`` para ``complete``.

    ``command`` substitui o executável (testes: um script que imita o CLI); ``popen`` também.
    """

    name = "cli-codex"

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
        self._catalog: list[dict[str, Any]] | None = None
        self._verified: set[str] = set()
        self.last_usage: dict | None = None

    @property
    def label(self) -> str:
        return f"Codex · {self.model or 'modelo padrão'}"

    # -------------------------------------------------------------- preparação
    def command(self) -> list[str]:
        if self._command is not None:
            return list(self._command)
        binary = resolve_binary("codex", BIN_ENV, npm_globs=NPM_EXE_GLOBS)
        if binary is None:
            raise ProviderUnavailable(MESSAGES[CODE_NOT_FOUND], CODE_NOT_FOUND)
        return [binary]

    async def _quick(self, args: list[str], *, env: dict[str, str] | None = None):
        argv = [*self.command(), *args]
        try:
            return await asyncio.to_thread(run_quick, argv, timeout=30.0, env=env)
        except FileNotFoundError as exc:
            raise ProviderUnavailable(MESSAGES[CODE_NOT_FOUND], CODE_NOT_FOUND) from exc
        except Exception as exc:  # noqa: BLE001 — tempo esgotado ou falha ao iniciar
            raise ProviderUnavailable(f"Não foi possível consultar o Codex CLI ({exc.__class__.__name__}).",
                                      CODE_ERROR) from exc

    async def _ensure_version(self) -> tuple[int, ...]:
        if self._version is not None:
            return self._version
        done = await self._quick(["--version"])
        version = parse_version(done.stdout.decode("utf-8", "replace"))
        if version is None:
            raise ProviderUnavailable("Não foi possível ler a versão do Codex CLI.", CODE_ERROR)
        if version < MIN_VERSION:
            raise ProviderUnavailable(
                f"O Codex CLI {version_text(version)} é antigo demais; o Henduran precisa da versão "
                f"{version_text(MIN_VERSION)} ou mais nova (atualize com codex update).",
                CODE_OUTDATED,
            )
        self._version = version
        return version

    async def _logged_in(self) -> bool | None:
        """``codex login status`` (não gasta cota; escreve na stderr); ``None`` se não deu para saber."""
        now = time.monotonic()
        if self._login is not None and now - self._login[0] < LOGIN_CACHE_S:
            return self._login[1]
        try:
            done = await self._quick(["login", "status"])
            text = done.stdout.decode("utf-8", "replace") + "\n" + done.stderr.decode("utf-8", "replace")
            logged, _ = parse_login(text)
        except ProviderUnavailable as exc:
            if exc.code == CODE_NOT_FOUND:
                raise
            logged = None
        self._login = (now, logged)
        return logged

    async def _models_catalog(self) -> list[dict[str, Any]]:
        """O catálogo de modelos do próprio CLI (``codex debug models``; não gasta cota)."""
        if self._catalog is not None:
            return self._catalog
        for args in (["debug", "models"], ["debug", "models", "--bundled"]):
            done = await self._quick(args)
            catalog = parse_catalog(done.stdout.decode("utf-8", "replace"))
            if catalog:
                self._catalog = catalog
                return catalog
        raise ProviderUnavailable("Não foi possível ler o catálogo de modelos do Codex CLI.", CODE_ERROR)

    async def resolve_model(self, model: str | None) -> tuple[str, dict[str, Any]]:
        """``(slug, entrada segura do catálogo)``. Sem modelo, o primeiro da lista do Codex.

        O modelo vai sempre explícito: um modelo fora do catálogo usaria a configuração padrão do
        Codex (com ferramentas); por isso um nome desconhecido recebe uma cópia da primeira entrada.
        """
        catalog = await self._models_catalog()
        listed = listed_models(catalog)
        slug = model or (listed[0] if listed else catalog[0]["slug"])
        entry = next((m for m in catalog if m.get("slug") == slug), None)
        if entry is None:
            first = listed[0] if listed else catalog[0]["slug"]
            entry = next(m for m in catalog if m.get("slug") == first)
        return slug, safe_catalog_entry(entry, slug)

    def config_args(self, *, catalog_file: str, instructions_file: str) -> list[str]:
        args = ["-c", f"model_catalog_json={toml_string(catalog_file)}",
                "-c", f"model_instructions_file={toml_string(instructions_file)}"]
        for item in SAFE_CONFIG:
            args += ["-c", item]
        return args

    async def _verify_no_tools(self, slug: str, work: WorkDir, catalog_file: str, instructions_file: str) -> None:
        """Confere, sem chamar a API, que o modelo não receberia nenhuma ferramenta (camada 4)."""
        if slug in self._verified:
            return
        home = work.inputs / "codex-home"
        home.mkdir(exist_ok=True)
        args = ["debug", "prompt-input", "-c", f"model={toml_string(slug)}",
                *self.config_args(catalog_file=catalog_file, instructions_file=instructions_file), "teste"]
        done = await self._quick(args, env=child_env({"CODEX_HOME": str(home)}))
        try:
            items = json.loads(done.stdout.decode("utf-8", "replace"))
        except ValueError as exc:
            detail = done.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["sem saída"]
            raise ProviderUnavailable(
                f"Não foi possível conferir as ferramentas do Codex CLI: {detail[0][:300]}", CODE_ERROR) from exc
        tools = prompt_tools(items)
        if tools:
            log.warning("%s: o Codex ainda oferece ferramentas (%s); chamada recusada", self.name, ", ".join(tools))
            raise ProviderUnavailable(UNSAFE_MESSAGE.format(tools=", ".join(tools[:5])), CODE_ERROR)
        self._verified.add(slug)

    def argv(self, slug: str, *, catalog_file: str, instructions_file: str, schema_file: str | None) -> list[str]:
        argv = [*self.command(), *EXEC_FLAGS, "--model", slug,
                *self.config_args(catalog_file=catalog_file, instructions_file=instructions_file)]
        if schema_file:
            argv += ["--output-schema", schema_file]
        argv.append("-")  # a conversa vem pela stdin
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
        if await self._logged_in() is False:
            raise ProviderUnavailable(MESSAGES[CODE_NOT_LOGGED_IN], CODE_NOT_LOGGED_IN)
        system, prompt = serialize_messages(messages)
        work = WorkDir()
        started = time.monotonic()
        parser = CodexEventParser()
        process: CliProcess | None = None
        try:
            slug, entry = await self.resolve_model(model)
            catalog_file = str(work.write("catalogo.json", json.dumps({"models": [entry]}, ensure_ascii=False)))
            instructions_file = str(work.write("sistema.txt", system or NEUTRAL_SYSTEM))
            schema_file = None
            if json_schema:
                schema_file = str(work.write("esquema.json", json.dumps(json_schema, ensure_ascii=False)))
            await self._verify_no_tools(slug, work, catalog_file, instructions_file)
            argv = self.argv(slug, catalog_file=catalog_file, instructions_file=instructions_file,
                             schema_file=schema_file)
            kwargs = {"popen": self._popen} if self._popen is not None else {}
            process = CliProcess(argv, cwd=work.cwd, stdin_text=prompt, **kwargs)
            deadline = asyncio.get_running_loop().time() + timeout
            async for line in process.lines(cancel, deadline):
                piece = parser.feed(line)
                if parser.forbidden is not None:
                    process.close()
                    log.warning("%s: o Codex tentou usar uma ferramenta (%s); processo encerrado",
                                self.name, parser.forbidden)
                    raise ProviderUnavailable(
                        f"O Codex tentou usar uma ferramenta ({parser.forbidden}); a chamada foi interrompida.",
                        CODE_ERROR)
                if piece and stream:
                    yield piece
            if process.outcome == "cancel":
                return
            if process.outcome == "timeout":
                raise ProviderUnavailable(MESSAGES[CODE_TIMEOUT], CODE_TIMEOUT)
            problem = parser.problem()
            if problem is not None:
                raise problem
            if not parser.completed:
                code = await process.wait()
                detail = process.stderr.strip().splitlines()[-1:] or [f"código de saída {code}"]
                raise ProviderUnavailable(f"O Codex CLI terminou sem resposta: {detail[0][:300]}", CODE_ERROR)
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
            if await self._logged_in() is False:
                raise ProviderUnavailable(MESSAGES[CODE_NOT_LOGGED_IN], CODE_NOT_LOGGED_IN)
        except ProviderUnavailable as exc:
            out.update(ready=False, code=exc.code, message=str(exc))
            return out
        out["ready"] = True
        return out

    async def list_models(self) -> list[str]:
        models = [m for m in (self.model, self.agent_model) if m]
        return list(dict.fromkeys(models)) or ["default"]


__all__ = [
    "ALLOWED_ITEMS", "CodexCliProvider", "CodexEventParser", "DISABLED_FEATURES", "EXEC_FLAGS", "MIN_VERSION",
    "SAFE_CONFIG", "listed_models", "parse_catalog", "parse_login", "prompt_tools", "safe_catalog_entry",
]
