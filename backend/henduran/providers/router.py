"""Roteador do Narrador: escolhe, com o app aberto, onde o Narrador roda (14-modelos.md, seção 13; ADR-081).

O resto do serviço continua falando com um único ``NarratorProvider``; o roteador delega cada chamada
ao provedor **ativo** naquele momento: ``local`` (``llama-server``), ``cli-claude``, ``cli-opencode``
ou ``cli-codex`` (``fake`` só pela variável, para testes).

- **A troca vale a partir da próxima chamada.** Cada ``stream_chat`` ou ``complete`` termina no
  provedor em que começou; o provedor antigo só é desligado quando as chamadas dele em curso acabam
  (o motor local é descarregado; o ``opencode serve`` é encerrado). Num mesmo turno, uma chamada de
  agente que **comece** depois da troca já vai para o provedor novo.
- **Escolha gravada** nas preferências (``narrator_provider`` e ``cli_models``) e restaurada ao abrir.
- **Sobreposição:** ``HENDURAN_PROVIDER`` (com ``HENDURAN_CLI_MODEL``/``HENDURAN_CLI_AGENT_MODEL``)
  prevalece sobre a escolha gravada e trava a troca (``ProviderLocked``), para desenvolvimento e testes.
- **OpenCode:** o servidor sobe em segundo plano quando o OpenCode passa a ser o ativo e é encerrado
  quando deixa de ser (ou com o serviço). Um teste de conexão com o OpenCode inativo sobe o servidor
  e o encerra no fim.
- **Estado dos CLIs** sem gastar cota: ``--version``; Claude ``auth status --json``; OpenCode
  ``opencode models`` (os modelos dos provedores com login ou gratuitos; lista vazia = sem login);
  Codex ``codex login status`` (só o tipo de login: conta ChatGPT ou chave de API) e
  ``codex debug models`` (o catálogo de modelos da conta, sem chamar o modelo).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import subprocess
import time
from collections import Counter
from collections.abc import AsyncIterator, Callable
from typing import Any

from henduran.ai.engine import EngineManager
from henduran.providers.base import ChatMessage, NarratorProvider, ProviderUnavailable
from henduran.providers.claude_cli import BIN_ENV as CLAUDE_BIN_ENV
from henduran.providers.claude_cli import MIN_VERSION as CLAUDE_MIN
from henduran.providers.claude_cli import ClaudeCliProvider
from henduran.providers.cli_common import (
    CODE_ERROR,
    CODE_NOT_FOUND,
    CODE_NOT_LOGGED_IN,
    CODE_OUTDATED,
    CODE_TIMEOUT,
    parse_version,
    resolve_binary,
    run_quick,
    version_text,
)
from henduran.providers.codex_cli import BIN_ENV as CODEX_BIN_ENV
from henduran.providers.codex_cli import MIN_VERSION as CODEX_MIN
from henduran.providers.codex_cli import NPM_EXE_GLOBS as CODEX_NPM_GLOBS
from henduran.providers.codex_cli import CodexCliProvider, listed_models, parse_catalog, parse_login
from henduran.providers.local import LocalLlamaProvider
from henduran.providers.opencode import BIN_ENV as OPENCODE_BIN_ENV
from henduran.providers.opencode import MIN_VERSION as OPENCODE_MIN
from henduran.providers.opencode import OpenCodeProvider, OpenCodeServer
from henduran.settings import CLI_PROVIDERS, NARRATOR_PROVIDERS, SettingsStore, validate_cli_model

log = logging.getLogger("henduran.providers.router")

CLI_TITLES = {"cli-claude": "Claude Code", "cli-opencode": "OpenCode", "cli-codex": "Codex"}
CLI_BINARIES = {"cli-claude": "claude", "cli-opencode": "opencode", "cli-codex": "codex"}
CLI_BIN_ENVS = {"cli-claude": CLAUDE_BIN_ENV, "cli-opencode": OPENCODE_BIN_ENV, "cli-codex": CODEX_BIN_ENV}
CLI_MIN_VERSIONS = {"cli-claude": CLAUDE_MIN, "cli-opencode": OPENCODE_MIN, "cli-codex": CODEX_MIN}
# Apelidos de modelo aceitos pelo Claude Code (o que a assinatura permitir).
CLAUDE_MODELS = ("sonnet", "opus", "haiku")
STATUS_CACHE_S = 30.0
PROBE_TIMEOUT_S = 30.0
TEST_TIMEOUT_S = 120.0
TEST_MESSAGES: list[ChatMessage] = [
    {"role": "system", "content": "Responda apenas com a palavra: ok"},
    {"role": "user", "content": "ok?"},
]
_MODEL_LINE = re.compile(r"^[A-Za-z0-9][^\s/]*/\S+$")

ClaudeFactory = Callable[[str | None, str | None], NarratorProvider]
CodexFactory = Callable[[str | None, str | None], NarratorProvider]
OpenCodeFactory = Callable[[str | None, str | None, Any], NarratorProvider]
Runner = Callable[..., subprocess.CompletedProcess]


class ProviderLocked(Exception):
    """A troca de provedor está travada pela variável ``HENDURAN_PROVIDER``."""


class ProviderRouter(NarratorProvider):
    """``NarratorProvider`` que delega ao provedor ativo e permite trocá-lo com o app aberto."""

    def __init__(
        self,
        engine: EngineManager,
        settings: SettingsStore,
        *,
        override: str | None = None,
        override_models: tuple[str | None, str | None] = (None, None),
        fake: NarratorProvider | None = None,
        local: NarratorProvider | None = None,
        claude_command: list[str] | None = None,
        opencode_command: list[str] | None = None,
        codex_command: list[str] | None = None,
        claude_factory: ClaudeFactory | None = None,
        opencode_factory: OpenCodeFactory | None = None,
        codex_factory: CodexFactory | None = None,
        opencode_server: Any | None = None,
        runner: Runner | None = None,
    ) -> None:
        self.engine = engine
        self.settings = settings
        self.override = override
        self._claude_command = claude_command
        self._opencode_command = opencode_command
        self._codex_command = codex_command
        self._runner = runner or run_quick
        self.opencode_server = opencode_server if opencode_server is not None else OpenCodeServer(opencode_command)
        self._claude_factory: ClaudeFactory = claude_factory or (
            lambda model, agent: ClaudeCliProvider(model=model, agent_model=agent, command=claude_command)
        )
        self._opencode_factory: OpenCodeFactory = opencode_factory or (
            lambda model, agent, server: OpenCodeProvider(model=model, agent_model=agent, server=server)
        )
        self._codex_factory: CodexFactory = codex_factory or (
            lambda model, agent: CodexCliProvider(model=model, agent_model=agent, command=codex_command)
        )
        self._providers: dict[str, NarratorProvider] = {"local": local or LocalLlamaProvider(engine)}
        if fake is not None:
            self._providers["fake"] = fake
        self._inflight: Counter[str] = Counter()
        self._retire: set[str] = set()
        self._tasks: set[asyncio.Task] = set()
        self._status_cache: dict[str, tuple[float, dict]] = {}
        self._lock = asyncio.Lock()
        if override:
            self.active = override
            if override in CLI_PROVIDERS:
                self._providers[override] = self._build(override, *override_models)
        else:
            self.active = settings.get("narrator_provider")
            if self.active in CLI_PROVIDERS:
                saved = self.saved_models(self.active)
                self._providers[self.active] = self._build(self.active, saved["model"], saved["agent_model"])

    # ------------------------------------------------------------------ provedores
    @property
    def name(self) -> str:  # type: ignore[override]
        return self.active

    @property
    def current(self) -> NarratorProvider:
        return self._providers[self.active]

    @property
    def label(self) -> str | None:
        return getattr(self.current, "label", None)

    @property
    def locked(self) -> bool:
        return self.override is not None

    def _build(self, name: str, model: str | None, agent_model: str | None) -> NarratorProvider:
        if name == "cli-claude":
            return self._claude_factory(model, agent_model)
        if name == "cli-codex":
            return self._codex_factory(model, agent_model)
        return self._opencode_factory(model, agent_model, self.opencode_server)

    def saved_models(self, name: str) -> dict[str, str | None]:
        entry = (self.settings.get("cli_models") or {}).get(name) or {}
        return {"model": entry.get("model"), "agent_model": entry.get("agent_model")}

    def models_of(self, name: str) -> dict[str, str | None]:
        """Modelos em uso (ou gravados) de um CLI: ``{"model", "agent_model"}`` (agentes ``None`` = o mesmo)."""
        provider = self._providers.get(name)
        if provider is not None and name in CLI_PROVIDERS:
            model = getattr(provider, "model", None)
            agent = getattr(provider, "agent_model", None)
            return {"model": model, "agent_model": agent if agent != model else None}
        return self.saved_models(name)

    # ------------------------------------------------------------------ chamadas
    def _acquire(self) -> tuple[str, NarratorProvider]:
        name = self.active
        self._inflight[name] += 1
        return name, self._providers[name]

    async def _release(self, name: str) -> None:
        self._inflight[name] -= 1
        if self._inflight[name] <= 0:
            del self._inflight[name]
            if name in self._retire and name != self.active:
                await self._do_retire(name)

    async def stream_chat(
        self,
        messages: list[ChatMessage],
        *,
        cancel: asyncio.Event | None = None,
    ) -> AsyncIterator[str]:
        name, target = self._acquire()
        try:
            gen = target.stream_chat(messages, cancel=cancel)
            try:
                async for piece in gen:
                    yield piece
            finally:
                await gen.aclose()  # type: ignore[attr-defined]
        finally:
            await asyncio.shield(self._release(name))

    async def complete(self, messages: list[ChatMessage], *, json_schema: dict | None = None) -> str:
        name, target = self._acquire()
        try:
            return await target.complete(messages, json_schema=json_schema)
        finally:
            await asyncio.shield(self._release(name))

    async def health(self) -> dict:
        out = dict(await self.current.health())
        out["name"] = self.active
        return out

    async def list_models(self) -> list[str]:
        return await self.current.list_models()

    # ------------------------------------------------------------------ troca
    async def switch(self, name: str, *, model: str | None = None, agent_model: str | None = None,
                     check: bool = True) -> dict:
        """Torna ``name`` o provedor ativo (com os modelos dados, no caso de um CLI) e grava a escolha.

        ``ProviderLocked`` com a variável definida; ``ValueError`` para nome ou modelo inválido;
        ``ProviderUnavailable`` se o CLI não estiver pronto (não encontrado, antigo, sem login).
        """
        if self.locked:
            raise ProviderLocked(f"O provedor está fixado pela variável HENDURAN_PROVIDER ({self.override}).")
        if name not in NARRATOR_PROVIDERS:
            raise ValueError(f"provedor deve ser um de {NARRATOR_PROVIDERS}")
        async with self._lock:
            if name in CLI_PROVIDERS:
                model = validate_cli_model(model, name)
                agent_model = validate_cli_model(agent_model, name)
                if check:
                    status = await self.cli_status(name, refresh=True)
                    if not status["ready"]:
                        raise ProviderUnavailable(status["message"], status["code"])
                previous = self._providers.get(name)
                self._providers[name] = self._build(name, model, agent_model)
                if previous is not None and previous is not self._providers[name] and name not in self._inflight:
                    await _close_quietly(previous, keep_server=True)
                models = dict(self.settings.get("cli_models") or {})
                models[name] = {"model": model, "agent_model": agent_model}
                self.settings.update(cli_models=models)
            old = self.active
            self.active = name
            self._retire.discard(name)
            self.settings.update(narrator_provider=name)
            if old != name:
                log.info("Narrador: de %s para %s", old, name)
                self._retire.add(old)
                if old not in self._inflight:
                    await self._do_retire(old)
            if name == "cli-opencode":
                self._spawn(self._warm_opencode())
        return self.state()

    async def use_local(self) -> None:
        """Volta ao modelo local (ao carregar um modelo pela tela); sem efeito com a variável definida."""
        if not self.locked and self.active != "local":
            await self.switch("local")

    async def _do_retire(self, name: str) -> None:
        """Desliga o que o provedor ``name`` deixou ligado, se ele não voltou a ser o ativo."""
        self._retire.discard(name)
        if name == self.active:
            return
        try:
            if name == "local":
                if self.engine.state in ("ready", "starting"):
                    log.info("Narrador por CLI: descarregando o modelo local")
                await self.engine.stop()
            elif name == "cli-opencode":
                await _stop_server(self.opencode_server)
        except Exception:  # noqa: BLE001 — desligar é melhor esforço
            log.exception("falha ao desligar o provedor %s", name)

    async def _warm_opencode(self) -> None:
        ensure = getattr(self.opencode_server, "ensure", None)
        if ensure is None:
            return
        try:
            await ensure()
        except ProviderUnavailable as exc:
            log.warning("o servidor do OpenCode não subiu: %s", exc)
        if self.active != "cli-opencode" and "cli-opencode" not in self._inflight:
            await _stop_server(self.opencode_server)

    def _spawn(self, coro: Any) -> None:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # ------------------------------------------------------------------ estado
    def state(self) -> dict:
        """Escolha atual para a interface (sem consultar os CLIs)."""
        return {
            "active": self.active,
            "label": self.label,
            "locked": self.locked,
            "cli_privacy_ack": bool(self.settings.get("cli_privacy_ack")),
            "welcome_guide": self.settings.get("welcome_guide"),
            "models": {name: self.models_of(name) for name in CLI_PROVIDERS},
        }

    def cached_status(self, name: str) -> dict | None:
        cached = self._status_cache.get(name)
        return cached[1] if cached else None

    async def cli_status(self, name: str, *, refresh: bool = False) -> dict:
        """Instalado, versão, login e modelos de um CLI, sem gastar cota (guardado por 30 s)."""
        if name not in CLI_PROVIDERS:
            raise ValueError(f"CLI deve ser um de {CLI_PROVIDERS}")
        cached = self._status_cache.get(name)
        if cached and not refresh and time.monotonic() - cached[0] < STATUS_CACHE_S:
            status = cached[1]
        else:
            probe = {"cli-claude": self._probe_claude, "cli-opencode": self._probe_opencode,
                     "cli-codex": self._probe_codex}[name]
            status = await asyncio.to_thread(probe)
            self._status_cache[name] = (time.monotonic(), status)
        return {**status, "in_use": self.active == name}

    def _command(self, name: str) -> list[str] | None:
        explicit = {"cli-claude": self._claude_command, "cli-opencode": self._opencode_command,
                    "cli-codex": self._codex_command}[name]
        if explicit is not None:
            return list(explicit)
        globs = CODEX_NPM_GLOBS if name == "cli-codex" else ()
        binary = resolve_binary(CLI_BINARIES[name], CLI_BIN_ENVS[name], npm_globs=globs)
        return [binary] if binary else None

    def _base_status(self, name: str) -> dict:
        return {
            "name": name, "title": CLI_TITLES[name], "command": CLI_BINARIES[name], "installed": False,
            "version": None, "logged_in": None, "account": None, "ready": False, "code": None, "message": None,
            "models": [],
        }

    def _version(self, name: str, command: list[str], out: dict) -> bool:
        title, minimum = CLI_TITLES[name], CLI_MIN_VERSIONS[name]
        try:
            done = self._runner([*command, "--version"], timeout=PROBE_TIMEOUT_S)
        except FileNotFoundError:
            out.update(code=CODE_NOT_FOUND, message=f"O {title} não foi encontrado neste computador.")
            return False
        except subprocess.TimeoutExpired:
            out.update(installed=True, code=CODE_TIMEOUT, message=f"O {title} demorou demais para responder.")
            return False
        except OSError as exc:
            out.update(code=CODE_ERROR, message=f"Não foi possível executar o {title} ({exc.__class__.__name__}).")
            return False
        out["installed"] = True
        version = parse_version(_text(done.stdout))
        if version is None:
            out.update(code=CODE_ERROR, message=f"Não foi possível ler a versão do {title}.")
            return False
        out["version"] = version_text(version)
        if version < minimum:
            out.update(code=CODE_OUTDATED, message=(
                f"O {title} {version_text(version)} é antigo demais; o Henduran precisa da versão "
                f"{version_text(minimum)} ou mais nova."))
            return False
        return True

    def _probe_claude(self) -> dict:
        out = self._base_status("cli-claude")
        command = self._command("cli-claude")
        if command is None:
            out.update(code=CODE_NOT_FOUND, message="O Claude Code não foi encontrado neste computador.")
            return out
        if not self._version("cli-claude", command, out):
            return out
        out["models"] = list(CLAUDE_MODELS)
        try:
            done = self._runner([*command, "auth", "status", "--json"], timeout=PROBE_TIMEOUT_S)
            data = json.loads(_text(done.stdout) or "{}")
        except Exception:  # noqa: BLE001 — sem resposta: não dá para afirmar nada
            data = None
        logged = data.get("loggedIn") if isinstance(data, dict) else None
        out["logged_in"] = logged if isinstance(logged, bool) else None
        if out["logged_in"] is False:
            out.update(code=CODE_NOT_LOGGED_IN, message="O Claude Code está instalado, mas sem login.")
            return out
        if isinstance(data, dict):
            plan = data.get("subscriptionType") or data.get("planTier")
            if isinstance(plan, str) and plan.strip():
                out["account"] = f"assinatura Claude {plan.strip().capitalize()}"
            elif isinstance(data.get("authMethod"), str):
                out["account"] = f"login por {data['authMethod']}"
        out["ready"] = True
        return out

    def _probe_opencode(self) -> dict:
        out = self._base_status("cli-opencode")
        command = self._command("cli-opencode")
        if command is None:
            out.update(code=CODE_NOT_FOUND, message="O OpenCode não foi encontrado neste computador.")
            return out
        if not self._version("cli-opencode", command, out):
            return out
        try:
            done = self._runner([*command, "models"], timeout=PROBE_TIMEOUT_S * 2)
            lines = [line.strip() for line in _text(done.stdout).splitlines()]
            models = [line for line in lines if _MODEL_LINE.match(line)]
        except Exception:  # noqa: BLE001 — sem resposta: não dá para afirmar nada
            models = None
        if models is None:
            out["logged_in"] = None
        else:
            out["models"] = models
            out["logged_in"] = bool(models)
            providers = list(dict.fromkeys(m.split("/", 1)[0] for m in models))
            if providers:
                out["account"] = "provedores: " + ", ".join(providers[:6]) + ("…" if len(providers) > 6 else "")
        if out["logged_in"] is False:
            out.update(code=CODE_NOT_LOGGED_IN,
                       message="O OpenCode está instalado, mas sem nenhum provedor de IA com login.")
            return out
        out["ready"] = True
        return out

    def _probe_codex(self) -> dict:
        out = self._base_status("cli-codex")
        command = self._command("cli-codex")
        if command is None:
            out.update(code=CODE_NOT_FOUND, message="O Codex não foi encontrado neste computador.")
            return out
        if not self._version("cli-codex", command, out):
            return out
        try:
            done = self._runner([*command, "login", "status"], timeout=PROBE_TIMEOUT_S)
            # O Codex escreve o estado do login na stderr.
            logged, account = parse_login(_text(done.stdout) + "\n" + _text(done.stderr))
        except Exception:  # noqa: BLE001 — sem resposta: não dá para afirmar nada
            logged, account = None, None
        out["logged_in"] = logged
        if logged is False:
            out.update(code=CODE_NOT_LOGGED_IN, message="O Codex está instalado, mas sem login.")
            return out
        out["account"] = account
        try:
            done = self._runner([*command, "debug", "models"], timeout=PROBE_TIMEOUT_S)
            out["models"] = listed_models(parse_catalog(_text(done.stdout)) or [])
        except Exception:  # noqa: BLE001 — sem catálogo, o campo de modelo fica livre
            out["models"] = []
        out["ready"] = True
        return out

    # ------------------------------------------------------------------ teste de conexão
    async def test_connection(self, name: str, model: str | None, *, timeout: float = TEST_TIMEOUT_S) -> dict:
        """Uma chamada curta ao CLI ``name`` com ``model``, sem trocar o ativo. Devolve o tempo."""
        if name not in CLI_PROVIDERS:
            raise ValueError(f"CLI deve ser um de {CLI_PROVIDERS}")
        model = validate_cli_model(model, name)
        provider = self._build(name, model, model)
        started = time.monotonic()
        out: dict[str, Any] = {"provider": name, "model": model}
        try:
            reply = await asyncio.wait_for(provider.complete(TEST_MESSAGES), timeout)
            out.update(ok=True, reply=reply.strip()[:80])
        except ProviderUnavailable as exc:
            out.update(ok=False, code=exc.code, message=str(exc))
        except asyncio.TimeoutError:
            out.update(ok=False, code=CODE_TIMEOUT, message=f"O {CLI_TITLES[name]} demorou demais para responder.")
        finally:
            out["seconds"] = round(time.monotonic() - started, 1)
            if name == "cli-opencode" and self.active != name and name not in self._inflight:
                await _stop_server(self.opencode_server)
        log.info("teste de conexão %s (%s): %s em %.1f s", name, model or "modelo padrão",
                 "ok" if out.get("ok") else out.get("code"), out["seconds"])
        return out

    # ------------------------------------------------------------------ encerramento
    async def aclose(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        for task in list(self._tasks):
            with contextlib.suppress(BaseException):
                await task
        for provider in self._providers.values():
            await _close_quietly(provider, keep_server=True)
        await _stop_server(self.opencode_server)

    def stop_now(self) -> None:
        stop = getattr(self.opencode_server, "stop_now", None)
        if stop is not None:
            stop()


def _text(data: bytes | str | None) -> str:
    if data is None:
        return ""
    return data.decode("utf-8", "replace") if isinstance(data, bytes) else data


async def _stop_server(server: Any) -> None:
    stop = getattr(server, "stop", None)
    if stop is None:
        return
    try:
        await stop()
    except Exception:  # noqa: BLE001
        log.exception("falha ao encerrar o servidor do OpenCode")


async def _close_quietly(provider: NarratorProvider, *, keep_server: bool) -> None:
    """Fecha clientes do provedor; o servidor do OpenCode é do roteador e fica de fora."""
    if keep_server and isinstance(provider, OpenCodeProvider):
        return
    close = getattr(provider, "aclose", None)
    if close is None:
        return
    with contextlib.suppress(Exception):
        await close()


__all__ = ["CLAUDE_MODELS", "CLI_TITLES", "ProviderLocked", "ProviderRouter"]
