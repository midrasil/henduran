"""Roteador do Narrador: troca de provedor com o app aberto (14-modelos.md, seção 13; ADR-081).

Sem rede: os CLIs são o ``fake_cli.py`` (mesmo dos testes da rodada 1) ou provedores simulados.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time

import httpx
import pytest

from henduran.paths import DataPaths
from henduran.providers.base import NarratorProvider, ProviderUnavailable
from henduran.providers.cli_common import clean_stale_workdirs
from henduran.providers.fake import FakeNarratorProvider
from henduran.providers.opencode import OpenCodeServer
from henduran.providers.router import ProviderLocked, ProviderRouter

from .conftest import open_settings, run_server
from .test_cli_providers import FAKE_CLI, FIXTURES, Spawned, fake_env  # noqa: F401 — fixture

MESSAGES = [{"role": "user", "content": "Olá"}]


class StubEngine:
    """O que o roteador usa do ``EngineManager``: ``state`` e ``stop``."""

    def __init__(self) -> None:
        self.state = "ready"
        self.stops = 0

    async def stop(self) -> dict:
        self.stops += 1
        self.state = "stopped"
        return {"state": "stopped"}


class Slow(NarratorProvider):
    """Provedor que responde devagar e marca quem respondeu."""

    def __init__(self, tag: str, pieces: int = 5, delay: float = 0.02, model: str | None = None,
                 agent_model: str | None = None) -> None:
        self.tag = tag
        self.pieces = pieces
        self.delay = delay
        self.model = model
        self.agent_model = agent_model or model
        self.label = f"{tag} · {model or 'modelo padrão'}"

    async def stream_chat(self, messages, *, cancel=None):
        for i in range(self.pieces):
            await asyncio.sleep(self.delay)
            yield f"{self.tag}{i} "

    async def complete(self, messages, *, json_schema=None) -> str:
        await asyncio.sleep(self.delay)
        return self.tag

    async def health(self) -> dict:
        return {"name": self.tag, "ready": True}

    async def list_models(self) -> list[str]:
        return [self.tag]


class StubServer:
    def __init__(self) -> None:
        self.ensures = 0
        self.stops = 0
        self.up = False

    async def ensure(self):
        self.ensures += 1
        self.up = True

    async def stop(self) -> None:
        self.stops += 1
        self.up = False

    def stop_now(self) -> None:
        self.up = False


def ready_runner(argv, timeout=30.0):
    """``run_quick`` simulado: versão nova, login feito, modelos do OpenCode."""
    import subprocess

    err = b""
    if argv[-1] == "--version":
        out = b"9.9.9"
    elif argv[-3:] == ["auth", "status", "--json"]:
        out = json.dumps({"loggedIn": True, "subscriptionType": "pro"}).encode()
    elif argv[-2:] == ["login", "status"]:
        out, err = b"", b"Logged in using ChatGPT\n"
    elif argv[-2:] == ["debug", "models"]:
        out = (FIXTURES / "codex_models.json").read_bytes()
    elif argv[-1] == "models":
        out = b"opencode/big-pickle\nopenai/gpt-teste\n"
    else:
        out = b""
    return subprocess.CompletedProcess(argv, 0, out, err)


@pytest.fixture
def settings(tmp_path):
    return open_settings(DataPaths(tmp_path / "dados").ensure())


def make_router(settings, *, engine=None, server=None, **kw) -> ProviderRouter:
    return ProviderRouter(
        engine or StubEngine(), settings,
        local=kw.pop("local", Slow("local")),
        claude_factory=lambda m, a: Slow("claude", model=m, agent_model=a),
        opencode_factory=lambda m, a, srv: Slow("opencode", model=m, agent_model=a),
        codex_factory=lambda m, a: Slow("codex", model=m, agent_model=a),
        opencode_server=server or StubServer(),
        claude_command=["claude"], opencode_command=["opencode"], codex_command=["codex"],
        runner=kw.pop("runner", ready_runner), **kw,
    )


async def collect(agen) -> list[str]:
    return [p async for p in agen]


# ------------------------------------------------------------------ escolha gravada e sobreposição
async def test_padrao_local_e_a_escolha_fica_gravada(settings):
    router = make_router(settings)
    assert router.name == "local"
    state = await router.switch("cli-claude", model="opus", agent_model="haiku")
    assert state["active"] == "cli-claude" and state["models"]["cli-claude"] == {"model": "opus", "agent_model": "haiku"}
    assert "".join(await collect(router.stream_chat(MESSAGES))).startswith("claude0")
    assert router.label == "claude · opus"
    # Ao abrir de novo, a escolha volta.
    again = make_router(settings)
    assert again.name == "cli-claude" and again.models_of("cli-claude") == {"model": "opus", "agent_model": "haiku"}
    assert await again.complete(MESSAGES) == "claude"


async def test_variavel_prevalece_e_trava_a_troca(settings):
    settings.update(narrator_provider="cli-claude")
    fake = FakeNarratorProvider(delay=0)
    router = make_router(settings, override="fake", fake=fake)
    assert router.name == "fake" and router.state()["locked"] is True
    with pytest.raises(ProviderLocked):
        await router.switch("local")
    await router.use_local()  # carregar um modelo com a variável definida não troca nada
    assert router.name == "fake" and settings.get("narrator_provider") == "cli-claude"
    cli = make_router(settings, override="cli-opencode", override_models=("openai/gpt-x", None))
    assert cli.name == "cli-opencode" and cli.models_of("cli-opencode")["model"] == "openai/gpt-x"


async def test_modelo_invalido_e_cli_sem_login(settings):
    router = make_router(settings)
    with pytest.raises(ValueError):
        await router.switch("cli-opencode", model="sem-barra")
    with pytest.raises(ValueError):
        await router.switch("cli-claude", model="--tools bash")

    def logged_out(argv, timeout=30.0):
        done = ready_runner(argv, timeout)
        if argv[-3:] == ["auth", "status", "--json"]:
            done.stdout = b'{"loggedIn": false}'
        return done

    router = make_router(settings, runner=logged_out)
    with pytest.raises(ProviderUnavailable) as err:
        await router.switch("cli-claude")
    assert err.value.code == "cli_not_logged_in" and router.name == "local"


# ------------------------------------------------------------------ troca no meio de uma geração
async def test_geracao_em_curso_termina_no_provedor_onde_comecou(settings):
    engine = StubEngine()
    router = make_router(settings, engine=engine, local=Slow("local", pieces=6, delay=0.03))
    stream = router.stream_chat(MESSAGES)
    first = await stream.__anext__()
    assert first == "local0 "
    await router.switch("cli-claude")
    # A próxima chamada já vai para o CLI; o motor local só é descarregado quando a geração acaba.
    assert await router.complete(MESSAGES) == "claude"
    assert engine.stops == 0
    rest = [piece async for piece in stream]
    assert rest == [f"local{i} " for i in range(1, 6)]
    assert engine.stops == 1 and engine.state == "stopped"


async def test_geracao_cancelada_tambem_libera_o_provedor(settings):
    engine = StubEngine()
    router = make_router(settings, engine=engine, local=Slow("local", pieces=50, delay=0.01))
    stream = router.stream_chat(MESSAGES)
    await stream.__anext__()
    await router.switch("cli-claude")
    await stream.aclose()  # o cliente fechou a conexão
    assert engine.stops == 1


async def test_voltar_antes_do_fim_nao_descarrega_o_local(settings):
    engine = StubEngine()
    router = make_router(settings, engine=engine, local=Slow("local", pieces=4, delay=0.02))
    stream = router.stream_chat(MESSAGES)
    await stream.__anext__()
    await router.switch("cli-claude")
    await router.use_local()
    await collect(stream)
    assert engine.stops == 0 and router.name == "local"


async def test_opencode_sobe_e_desce_conforme_a_escolha(settings):
    server = StubServer()
    router = make_router(settings, server=server)
    await router.switch("cli-opencode", model="openai/gpt-teste")
    await asyncio.sleep(0.05)
    assert server.ensures == 1 and server.up
    await router.switch("local")
    assert server.stops >= 1 and not server.up
    await router.aclose()


async def test_nenhum_processo_orfao_do_opencode(settings, fake_env, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_CLI_VERSION", "1.19.6")
    spawned = Spawned()
    server = OpenCodeServer(command=FAKE_CLI, popen=spawned, ready_timeout=30)
    router = make_router(settings, server=server)
    await router.switch("cli-opencode", model="openai/gpt-teste")
    for _ in range(200):
        if server.running():
            break
        await asyncio.sleep(0.05)
    assert server.running() and spawned.procs
    work = server.work
    await router.switch("cli-claude")
    assert all(p.poll() is not None for p in spawned.procs)
    assert work is not None and not work.root.exists()
    await router.switch("cli-opencode", model="openai/gpt-teste")
    await asyncio.sleep(0)
    await router.aclose()  # encerrar o serviço no meio da subida também não deixa processo
    for proc in spawned.procs:
        proc.wait(10)
    assert all(p.poll() is not None for p in spawned.procs)


# ------------------------------------------------------------------ estado e teste de cada CLI
async def test_estado_dos_clis_com_o_cli_simulado(settings, fake_env, monkeypatch):  # noqa: F811
    router = ProviderRouter(StubEngine(), settings, claude_command=FAKE_CLI, opencode_command=FAKE_CLI,
                            opencode_server=StubServer())
    monkeypatch.setenv("FAKE_CLI_AUTH", json.dumps({"loggedIn": True, "subscriptionType": "max", "email": "x@y"}))
    claude = await router.cli_status("cli-claude", refresh=True)
    assert claude["installed"] and claude["ready"] and claude["version"] == "2.1.332"
    assert claude["logged_in"] is True and claude["account"] == "assinatura Claude Max"
    assert "x@y" not in json.dumps(claude)  # o Henduran não mostra nem guarda o e-mail da conta
    assert claude["models"] == ["sonnet", "opus", "haiku"]

    monkeypatch.setenv("FAKE_CLI_AUTH", json.dumps({"loggedIn": False}))
    assert (await router.cli_status("cli-claude"))["ready"] is True  # guardado por 30 s
    no_login = await router.cli_status("cli-claude", refresh=True)
    assert no_login["ready"] is False and no_login["code"] == "cli_not_logged_in" and no_login["installed"]

    monkeypatch.setenv("FAKE_CLI_VERSION", "1.19.6")
    opencode = await router.cli_status("cli-opencode", refresh=True)
    assert opencode["ready"] and opencode["models"] == ["opencode/big-pickle", "openai/gpt-teste"]
    assert opencode["account"] == "provedores: opencode, openai"
    monkeypatch.setenv("FAKE_CLI_MODELS", "")
    empty = await router.cli_status("cli-opencode", refresh=True)
    assert empty["ready"] is False and empty["code"] == "cli_not_logged_in"
    monkeypatch.setenv("FAKE_CLI_VERSION", "1.2.0")
    old = await router.cli_status("cli-opencode", refresh=True)
    assert old["code"] == "cli_outdated" and old["installed"]


async def test_estado_do_codex_com_o_cli_simulado(settings, fake_env, monkeypatch):  # noqa: F811
    router = ProviderRouter(StubEngine(), settings, codex_command=FAKE_CLI, opencode_server=StubServer())
    monkeypatch.setenv("FAKE_CLI_VERSION", "codex-cli 0.170.0")
    status = await router.cli_status("cli-codex", refresh=True)
    assert status["installed"] and status["ready"] and status["version"] == "0.170.0"
    assert status["title"] == "Codex" and status["command"] == "codex"
    assert status["logged_in"] is True and status["account"] == "conta ChatGPT"
    assert status["models"] == ["gpt-5.6-sol", "gpt-5.6-luna"]  # do catálogo do CLI, sem o modelo oculto
    monkeypatch.setenv("FAKE_CLI_LOGIN", "Logged in using an API key - sk-proj-***abcd")
    api_key = await router.cli_status("cli-codex", refresh=True)
    assert api_key["account"] == "chave de API" and "sk-" not in json.dumps(api_key)
    monkeypatch.setenv("FAKE_CLI_LOGIN", "Not logged in")
    no_login = await router.cli_status("cli-codex", refresh=True)
    assert no_login["ready"] is False and no_login["code"] == "cli_not_logged_in" and no_login["installed"]
    monkeypatch.setenv("FAKE_CLI_VERSION", "codex-cli 0.150.0")
    old = await router.cli_status("cli-codex", refresh=True)
    assert old["code"] == "cli_outdated"


async def test_troca_para_o_codex_e_teste_de_conexao(settings, fake_env, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_CLI_VERSION", "codex-cli 0.170.0")
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "codex_stream_ok.jsonl"))
    router = ProviderRouter(StubEngine(), settings, local=Slow("local"), codex_command=FAKE_CLI,
                            opencode_server=StubServer())
    out = await router.test_connection("cli-codex", "gpt-5.6-luna")
    assert out["ok"] is True and out["reply"] == "ok" and router.name == "local"
    argv = json.loads(fake_env.read_text(encoding="utf-8"))["argv"]
    assert argv[argv.index("--model") + 1] == "gpt-5.6-luna" and "--ignore-user-config" in argv
    state = await router.switch("cli-codex", model="gpt-5.6-sol")
    assert state["active"] == "cli-codex" and state["label"] == "Codex · gpt-5.6-sol"
    assert state["models"]["cli-codex"] == {"model": "gpt-5.6-sol", "agent_model": None}
    assert "".join(await collect(router.stream_chat(MESSAGES))) == "ok"
    again = ProviderRouter(StubEngine(), settings, codex_command=FAKE_CLI, opencode_server=StubServer())
    assert again.name == "cli-codex" and again.label == "Codex · gpt-5.6-sol"
    with pytest.raises(ValueError):
        await router.switch("cli-codex", model="-c")
    locked = ProviderRouter(StubEngine(), settings, override="cli-codex", override_models=("gpt-5.6-luna", None),
                            codex_command=FAKE_CLI, opencode_server=StubServer())
    assert locked.locked and locked.label == "Codex · gpt-5.6-luna"


async def test_cli_nao_encontrado(settings, tmp_path):
    missing = [str(tmp_path / "nao-existe" / "claude.exe")]
    router = ProviderRouter(StubEngine(), settings, claude_command=missing, opencode_command=missing,
                            opencode_server=StubServer())
    claude = await router.cli_status("cli-claude", refresh=True)
    assert claude["installed"] is False and claude["code"] == "cli_not_found" and claude["command"] == "claude"
    with pytest.raises(ProviderUnavailable) as err:
        await router.switch("cli-claude")
    assert err.value.code == "cli_not_found"


async def test_testar_conexao_nao_troca_o_ativo(settings, fake_env, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "claude_json_ok.jsonl"))
    router = ProviderRouter(StubEngine(), settings, local=Slow("local"), claude_command=FAKE_CLI,
                            opencode_command=FAKE_CLI, opencode_server=StubServer())
    out = await router.test_connection("cli-claude", "haiku")
    assert out["ok"] is True and out["model"] == "haiku" and out["seconds"] >= 0
    argv = json.loads(fake_env.read_text(encoding="utf-8"))["argv"]
    assert argv[argv.index("--model") + 1] == "haiku" and argv[argv.index("--tools") + 1] == ""
    assert router.name == "local"
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "claude_not_logged_in.jsonl"))
    bad = await router.test_connection("cli-claude", "haiku")
    assert bad["ok"] is False and bad["code"] == "cli_not_logged_in"


async def test_testar_conexao_do_opencode_inativo_desliga_o_servidor(settings):
    server = StubServer()
    router = make_router(settings, server=server)
    out = await router.test_connection("cli-opencode", "openai/gpt-teste")
    assert out["ok"] is True and server.stops == 1 and router.name == "local"


# ------------------------------------------------------------------ pastas temporárias antigas
def test_limpa_pastas_antigas_que_ninguem_usa(tmp_path):
    old = time.time() - 3600
    stale = tmp_path / "henduran-opencode-abc"
    (stale / "trabalho").mkdir(parents=True)
    (stale / "entrada").mkdir()
    (stale / "entrada" / "servidor.log").write_text("x", encoding="utf-8")
    recent = tmp_path / "henduran-cli-novo"
    recent.mkdir()
    other = tmp_path / "outro-programa"
    other.mkdir()
    busy = tmp_path / "henduran-opencode-em-uso"
    busy.mkdir()
    handle = open(busy / "servidor.log", "w", encoding="utf-8")  # noqa: SIM115 — simula o servidor vivo
    try:
        for path in (stale, other, busy):
            os.utime(path, (old, old))
        removed = clean_stale_workdirs(tmp_path)
    finally:
        handle.close()
    assert not stale.exists() and recent.exists() and other.exists()
    if sys.platform == "win32":
        assert busy.exists() and removed == 1  # o Windows não deixa renomear pasta com arquivo aberto


# ------------------------------------------------------------------ API
@pytest.fixture
def api(settings):
    engine = StubEngine()
    router = make_router(settings, engine=engine)
    with run_server(router) as srv:
        yield srv, router, engine


def test_api_troca_estado_e_teste(api):
    srv, router, engine = api
    url, auth = srv.base_url, srv.auth
    state = httpx.get(f"{url}/narrator", headers=auth).json()
    assert state["active"] == "local" and state["locked"] is False and state["welcome_guide"] is None
    clis = httpx.get(f"{url}/narrator/cli", headers=auth).json()
    assert clis["cli-claude"]["ready"] and clis["cli-opencode"]["models"]
    assert clis["cli-codex"]["ready"] and clis["cli-codex"]["models"] == ["gpt-5.6-sol", "gpt-5.6-luna"]
    codex = httpx.post(f"{url}/narrator", headers=auth, json={"provider": "cli-codex", "model": "gpt-5.6-sol"})
    assert codex.status_code == 200 and codex.json()["label"] == "codex · gpt-5.6-sol"
    bad = httpx.post(f"{url}/narrator", headers=auth, json={"provider": "cli-opencode", "model": "sem-barra"})
    assert bad.status_code == 400 and bad.json()["detail"]["code"] == "modelo_invalido"
    ok = httpx.post(f"{url}/narrator", headers=auth, json={"provider": "cli-claude", "model": "sonnet"})
    assert ok.status_code == 200 and ok.json()["active"] == "cli-claude"
    assert engine.stops == 1  # o modelo local foi descarregado
    test = httpx.post(f"{url}/narrator/test", headers=auth, json={"provider": "cli-opencode", "model": "openai/x"},
                      timeout=30).json()
    assert test["ok"] is True and router.name == "cli-claude"
    prefs = httpx.post(f"{url}/narrator/preferences", headers=auth,
                       json={"cli_privacy_ack": True, "welcome_guide": "pulado"}).json()
    assert prefs["cli_privacy_ack"] is True and prefs["welcome_guide"] == "pulado"
    reset = httpx.post(f"{url}/narrator/preferences", headers=auth, json={"welcome_guide": "pendente"}).json()
    assert reset["welcome_guide"] is None and reset["cli_privacy_ack"] is True


def test_api_provedor_fixo_responde_409(settings):
    router = make_router(settings, override="fake", fake=FakeNarratorProvider(delay=0))
    with run_server(router) as srv:
        resp = httpx.post(f"{srv.base_url}/narrator", headers=srv.auth, json={"provider": "local"})
        assert resp.status_code == 409 and resp.json()["detail"]["code"] == "provedor_fixo"


def test_api_sem_roteador_responde_503(fast_server):
    resp = httpx.get(f"{fast_server.base_url}/narrator", headers=fast_server.auth)
    assert resp.status_code == 503


def test_api_cli_sem_login_responde_409(settings):
    def logged_out(argv, timeout=30.0):
        done = ready_runner(argv, timeout)
        if argv[-1] == "models":
            done.stdout = b""
        return done

    router = make_router(settings, runner=logged_out)
    with run_server(router) as srv:
        resp = httpx.post(f"{srv.base_url}/narrator", headers=srv.auth,
                          json={"provider": "cli-opencode", "model": "openai/x"})
        assert resp.status_code == 409 and resp.json()["detail"]["code"] == "cli_not_logged_in"
        assert httpx.get(f"{srv.base_url}/narrator", headers=srv.auth).json()["active"] == "local"

