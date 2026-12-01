"""Contrato dos provedores por CLI (ADR-081), sem rede.

As saídas em ``tests/fixtures/cli/`` foram gravadas de chamadas reais e curtas (prompt "Responda só:
ok" e um JSON simples) em 2026-11-30, com Claude Code 2.1.332 e OpenCode 1.19.6; caminhos locais
trocados por ``C:/Temp/henduran-cli/trabalho`` e cabeçalhos/conteúdo cifrado removidos. Os CLIs
são imitados por ``tests/fake_cli.py`` (processos de verdade) e o servidor do OpenCode por um
transporte ``httpx`` simulado.
"""

from __future__ import annotations

import asyncio
import base64
import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from henduran.ai.llm_client import LAST_USAGE
from henduran.providers.base import ProviderUnavailable
from henduran.providers.claude_cli import ClaudeCliProvider, ClaudeStreamParser
from henduran.providers.cli_common import resolve_binary, serialize_messages
from henduran.providers.opencode import (
    AGENT,
    Endpoint,
    EventStream,
    OpenCodeProvider,
    OpenCodeServer,
    server_config,
)

FIXTURES = Path(__file__).parent / "fixtures" / "cli"
FAKE_CLI = [sys.executable, str(Path(__file__).parent / "fake_cli.py")]
APP_ROOT = Path(__file__).resolve().parents[2]
SYSTEM = "Você é o Narrador de teste."
MESSAGES = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "Responda só: ok"}]
SCHEMA = {"type": "object", "properties": {"resposta": {"type": "string"}}, "required": ["resposta"]}


async def collect(agen) -> list[str]:
    return [piece async for piece in agen]


class Spawned:
    """``popen`` que guarda os processos criados (para conferir se foram encerrados)."""

    def __init__(self) -> None:
        self.procs: list[subprocess.Popen] = []

    def __call__(self, *args, **kwargs) -> subprocess.Popen:
        proc = subprocess.Popen(*args, **kwargs)
        self.procs.append(proc)
        return proc


@pytest.fixture
def fake_env(monkeypatch, tmp_path):
    record = tmp_path / "registro.json"
    monkeypatch.setenv("FAKE_CLI_RECORD", str(record))
    monkeypatch.setenv("FAKE_CLI_RECORD_DEBUG", str(tmp_path / "registro-debug.json"))
    for name in ("FAKE_CLI_FIXTURE", "FAKE_CLI_SLEEP", "FAKE_CLI_EXIT", "FAKE_CLI_VERSION", "FAKE_CLI_AUTH",
                 "FAKE_CLI_DELAY", "FAKE_CLI_STDERR", "FAKE_CLI_LOGIN", "FAKE_CLI_CODEX_MODELS",
                 "FAKE_CLI_PROMPT_INPUT", "FAKE_CLI_MODELS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HENDURAN_TOKEN", "segredo-do-servico")
    return record


def claude(**kwargs) -> ClaudeCliProvider:
    return ClaudeCliProvider(command=FAKE_CLI, **kwargs)


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


# ================================================================== comum
def test_historico_serializado_com_papeis_e_em_ordem():
    system, prompt = serialize_messages(MESSAGES)
    assert system == SYSTEM and prompt == "Responda só: ok"
    msgs = [
        {"role": "system", "content": "A"},
        {"role": "user", "content": "primeira"},
        {"role": "assistant", "content": "resposta </mensagem> fim"},
        {"role": "system", "content": "B"},
        {"role": "user", "content": "segunda"},
    ]
    system, prompt = serialize_messages(msgs)
    assert system == "A\n\nB"
    first = prompt.index('<mensagem papel="usuário">\nprimeira')
    middle = prompt.index('<mensagem papel="assistente">\nresposta </ mensagem> fim')
    last = prompt.index('<mensagem papel="usuário">\nsegunda')
    assert first < middle < last
    assert prompt.index("[Responda agora") < last


def test_binario_ausente_ou_atalho_cmd(monkeypatch, tmp_path):
    monkeypatch.setenv("HENDURAN_CLAUDE_BIN", str(tmp_path / "nao-existe.exe"))
    assert resolve_binary("claude", "HENDURAN_CLAUDE_BIN") is None
    shim = tmp_path / "opencode.cmd"
    shim.write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setenv("HENDURAN_OPENCODE_BIN", str(shim))
    assert resolve_binary("opencode", "HENDURAN_OPENCODE_BIN") is None  # .cmd sem o .exe ao lado
    exe = tmp_path / "node_modules" / "opencode-ai" / "bin" / "opencode.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert resolve_binary("opencode", "HENDURAN_OPENCODE_BIN") == str(exe)


# ================================================================== Claude
async def test_claude_linha_de_comando_sem_ferramentas_e_pasta_temporaria(fake_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "claude_stream_ok.jsonl"))
    provider = claude(model="haiku")
    pieces = await collect(provider.stream_chat(MESSAGES))
    assert pieces == ["ok"]
    rec = json.loads(fake_env.read_text(encoding="utf-8"))
    argv = rec["argv"]
    # Nenhuma ferramenta, nenhum MCP, nenhuma configuração, nada gravado.
    assert argv[argv.index("--tools") + 1] == ""
    assert argv[argv.index("--setting-sources") + 1] == ""
    for flag in ("-p", "--safe-mode", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
                 "--include-partial-messages", "--verbose"):
        assert flag in argv
    assert argv[argv.index("--output-format") + 1] == "stream-json"
    assert argv[argv.index("--model") + 1] == "haiku"
    for forbidden in ("--mcp-config", "--allowedTools", "--allowed-tools", "--add-dir", "--dangerously-skip-permissions",
                      "--permission-mode", "--settings", "--json-schema", "--resume", "--continue"):
        assert forbidden not in argv
    # Pasta temporária vazia, fora do app; o sistema vai por arquivo fora dela; a conversa pela stdin.
    cwd = Path(rec["cwd"])
    assert rec["cwd_entries"] == []
    assert not _inside(cwd, APP_ROOT)
    assert not cwd.exists()  # removida no fim
    system_file = Path(argv[argv.index("--system-prompt-file") + 1])
    assert not _inside(system_file, cwd)
    assert rec["system"] == SYSTEM
    assert rec["stdin"] == "Responda só: ok"
    assert SYSTEM not in " ".join(argv) and "Responda só" not in " ".join(argv)
    assert "HENDURAN_TOKEN" not in rec["env"]
    assert provider.last_usage == {"prompt_tokens": 2 + 655, "completion_tokens": 4}


async def test_claude_complete_com_esquema_devolve_o_json_e_mede_tokens(fake_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "claude_json_ok.jsonl"))
    provider = claude(model="sonnet", agent_model="haiku")
    LAST_USAGE.set(None)
    raw = await provider.complete(MESSAGES, json_schema=SCHEMA)
    assert json.loads(raw) == {"resposta": '{"resposta": "ok"}'}  # o structured_output gravado
    argv = json.loads(fake_env.read_text(encoding="utf-8"))["argv"]
    assert json.loads(argv[argv.index("--json-schema") + 1]) == SCHEMA
    assert argv[argv.index("--model") + 1] == "haiku"  # modelo dos agentes
    assert "--include-partial-messages" not in argv
    assert argv[argv.index("--tools") + 1] == ""
    assert LAST_USAGE.get() == {"prompt_tokens": 2 + 1178, "completion_tokens": 63}


def test_claude_parser_le_o_streaming_gravado():
    parser = ClaudeStreamParser()
    pieces = [p for line in (FIXTURES / "claude_stream_ok.jsonl").read_text(encoding="utf-8").splitlines()
              if (p := parser.feed(line))]
    assert pieces == ["ok"]
    assert parser.problem() is None and parser.final_text() == "ok"
    assert parser.feed("não é json") is None


async def test_claude_sem_login(fake_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "claude_not_logged_in.jsonl"))
    monkeypatch.setenv("FAKE_CLI_EXIT", "1")
    with pytest.raises(ProviderUnavailable) as err:
        await collect(claude().stream_chat(MESSAGES))
    assert err.value.code == "cli_not_logged_in"
    with pytest.raises(ProviderUnavailable) as err:
        await claude().complete(MESSAGES, json_schema=SCHEMA)
    assert err.value.code == "cli_not_logged_in"


async def test_claude_cota_esgotada(fake_env, monkeypatch, tmp_path):
    lines = [
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "limite"}]}, "error": "rate_limit"},
        {"type": "rate_limit_event", "rate_limit_info": {"status": "rejected"}},
        {"type": "result", "subtype": "success", "is_error": True, "result": "You've hit your limit",
         "api_error_status": 429},
    ]
    fixture = tmp_path / "cota.jsonl"
    fixture.write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(fixture))
    monkeypatch.setenv("FAKE_CLI_EXIT", "1")
    with pytest.raises(ProviderUnavailable) as err:
        await collect(claude().stream_chat(MESSAGES))
    assert err.value.code == "cli_quota"


async def test_claude_ausente_e_versao_antiga(fake_env, monkeypatch, tmp_path):
    missing = ClaudeCliProvider(command=[str(tmp_path / "nao-existe" / "claude.exe")])
    with pytest.raises(ProviderUnavailable) as err:
        await collect(missing.stream_chat(MESSAGES))
    assert err.value.code == "cli_not_found"
    monkeypatch.setenv("HENDURAN_CLAUDE_BIN", str(tmp_path / "nao-existe.exe"))
    health = await ClaudeCliProvider().health()
    assert health["ready"] is False and health["code"] == "cli_not_found"
    monkeypatch.setenv("FAKE_CLI_VERSION", "2.0.9 (Claude Code)")
    with pytest.raises(ProviderUnavailable) as err:
        await claude().complete(MESSAGES)
    assert err.value.code == "cli_outdated"


async def test_claude_saida_sem_resultado_mostra_a_stderr(fake_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_EXIT", "2")
    monkeypatch.setenv("FAKE_CLI_STDERR", "error: unknown option '--algo'\n")
    with pytest.raises(ProviderUnavailable) as err:
        await claude().complete(MESSAGES)
    assert err.value.code == "cli_error" and "--algo" in str(err.value)


async def test_claude_health_confere_o_login_sem_gastar_cota(fake_env, monkeypatch):
    health = await claude().health()
    assert health["ready"] is True and health["version"] == "2.1.332" and health["name"] == "cli-claude"
    monkeypatch.setenv("FAKE_CLI_AUTH", '{"loggedIn": false, "authMethod": "none"}')
    health = await claude().health()
    assert health["ready"] is False and health["code"] == "cli_not_logged_in"
    assert await claude(model="opus", agent_model="haiku").list_models() == ["opus", "haiku"]


async def test_claude_tempo_esgotado_encerra_o_processo(fake_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_SLEEP", "60")
    spawned = Spawned()
    provider = ClaudeCliProvider(command=FAKE_CLI, popen=spawned, stream_timeout=1.0)
    started = time.monotonic()
    with pytest.raises(ProviderUnavailable) as err:
        await collect(provider.stream_chat(MESSAGES))
    assert err.value.code == "cli_timeout"
    assert time.monotonic() - started < 20
    assert spawned.procs and all(p.poll() is not None for p in spawned.procs)


async def test_claude_cancelamento_encerra_o_processo(fake_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "claude_stream_ok.jsonl"))
    monkeypatch.setenv("FAKE_CLI_SLEEP", "60")  # depois da saída, o processo continuaria vivo
    spawned = Spawned()
    provider = ClaudeCliProvider(command=FAKE_CLI, popen=spawned)
    cancel = asyncio.Event()
    pieces = []
    started = time.monotonic()
    async for piece in provider.stream_chat(MESSAGES, cancel=cancel):
        pieces.append(piece)
        cancel.set()
    assert pieces == ["ok"]
    assert time.monotonic() - started < 20
    assert spawned.procs and all(p.poll() is not None for p in spawned.procs)


async def test_claude_tarefa_cancelada_encerra_o_processo(fake_env, monkeypatch):
    """O ``run_fill`` cancela a tarefa do agente (tempo limite ou cancelamento da Cena)."""
    monkeypatch.setenv("FAKE_CLI_SLEEP", "60")
    spawned = Spawned()
    provider = ClaudeCliProvider(command=FAKE_CLI, popen=spawned)
    task = asyncio.ensure_future(provider.complete(MESSAGES, json_schema=SCHEMA))
    for _ in range(200):
        if spawned.procs:
            break
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.3)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert spawned.procs and all(p.poll() is not None for p in spawned.procs)


# ================================================================== OpenCode
class FakeServer:
    def __init__(self) -> None:
        self.endpoint = Endpoint("http://opencode.test", "senha-de-teste")

    async def ensure(self) -> Endpoint:
        return self.endpoint


def _sse(path: Path) -> list[bytes]:
    return [chunk.encode("utf-8") + b"\n\n" for chunk in path.read_text(encoding="utf-8").split("\n\n") if chunk.strip()]


def _session_id(path: Path) -> str:
    for chunk in path.read_text(encoding="utf-8").split("\n\n"):
        data = json.loads(chunk.strip()[5:]) if chunk.strip() else {}
        sid = (data.get("properties") or {}).get("sessionID")
        if sid:
            return sid
    raise AssertionError("fixture sem sessão")


class OpenCodeMock:
    """Servidor do OpenCode simulado a partir das saídas gravadas."""

    def __init__(self, *, events: Path | None = None, final: dict | None = None, message: dict | None = None,
                 session_id: str = "ses_teste", hang_after: int | None = None) -> None:
        self.requests: list[tuple[str, str, dict | None]] = []
        self.events = _sse(events) if events else []
        self.final = final
        self.message = message
        self.session_id = session_id
        self.hang_after = hang_after
        self.release = asyncio.Event()
        self.connected = ["openai"]

    async def _stream(self):
        for index, chunk in enumerate(self.events):
            if self.hang_after is not None and index >= self.hang_after:
                await self.release.wait()
                return
            yield chunk
            await asyncio.sleep(0)

    async def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.method, request.url.path, body))
        expected = "Basic " + base64.b64encode(b"opencode:senha-de-teste").decode()
        assert request.headers.get("Authorization") == expected
        path = request.url.path
        if path == "/provider":
            return httpx.Response(200, json={"all": [], "default": {}, "connected": self.connected})
        if path == "/experimental/tool/ids":
            return httpx.Response(200, json=["invalid", "bash", "read", "edit", "write", "webfetch", "task"])
        if path == "/session" and request.method == "POST":
            return httpx.Response(200, json={"id": self.session_id})
        if path == "/event":
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=self._stream())
        if path.endswith("/prompt_async"):
            return httpx.Response(204)
        if path.endswith("/message") and request.method == "GET":
            return httpx.Response(200, json=[{"info": {"role": "user"}, "parts": []}, self.final])
        if path.endswith("/message") and request.method == "POST":
            return httpx.Response(200, json=self.message)
        if path.endswith("/abort"):
            return httpx.Response(200, json=True)
        if request.method == "DELETE":
            return httpx.Response(200, json=True)
        return httpx.Response(404)

    def paths(self, method: str) -> list[str]:
        return [p for m, p, _ in self.requests if m == method]

    def body(self, suffix: str) -> dict:
        return next(b for m, p, b in self.requests if p.endswith(suffix) and m == "POST")


def opencode(mock: OpenCodeMock, **kwargs) -> OpenCodeProvider:
    return OpenCodeProvider(server=FakeServer(), transport=httpx.MockTransport(mock.handler), **kwargs)


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


async def test_opencode_streaming_das_saidas_gravadas_sem_ferramentas():
    events = FIXTURES / "opencode_stream_events.txt"
    sid = _session_id(events)
    mock = OpenCodeMock(events=events, final=_load("opencode_stream_final.json"), session_id=sid)
    provider = opencode(mock, model="openai/gpt-5.6-terra")
    text = "".join(await collect(provider.stream_chat(MESSAGES)))
    assert text == "O mar é azul e profundo.  \nAs ondas dançam na areia.  \nO cheiro de sal acalma."
    session = mock.body("/session")
    assert session["permission"] == [{"permission": "*", "pattern": "*", "action": "deny"}]
    body = mock.body("/prompt_async")
    assert body["agent"] == AGENT
    assert body["system"] == SYSTEM
    assert body["parts"] == [{"type": "text", "text": "Responda só: ok"}]
    assert body["model"] == {"providerID": "openai", "modelID": "gpt-5.6-terra"}
    assert body["tools"] and not any(body["tools"].values())
    assert {"bash", "read", "edit", "write", "webfetch", "task"} <= set(body["tools"])
    assert "format" not in body
    assert f"/session/{sid}" in mock.paths("DELETE")  # a sessão não fica no histórico do usuário
    assert f"/session/{sid}/abort" not in mock.paths("POST")
    assert provider.last_usage == {"prompt_tokens": 180, "completion_tokens": 27}


async def test_opencode_complete_com_esquema_e_medicao():
    message = _load("opencode_json_message.json")
    mock = OpenCodeMock(message=message, session_id=message["info"]["sessionID"])
    provider = opencode(mock, model="openai/gpt-5.6-terra", agent_model="openai/gpt-5.6-luna")
    LAST_USAGE.set(None)
    raw = await provider.complete(MESSAGES, json_schema=SCHEMA)
    assert json.loads(raw) == {"resposta": "ok"}
    body = mock.body("/message")
    assert body["format"] == {"type": "json_schema", "schema": SCHEMA}
    assert body["model"] == {"providerID": "openai", "modelID": "gpt-5.6-luna"}
    assert "StructuredOutput" not in body["tools"] and not any(body["tools"].values())
    assert LAST_USAGE.get() == {"prompt_tokens": 332, "completion_tokens": 22 + 16}
    assert mock.paths("DELETE")


async def test_opencode_complete_sem_saida_estruturada_usa_o_texto():
    message = _load("opencode_json_message.json")
    message["info"]["structured"] = None
    message["info"]["error"] = {"name": "StructuredOutputError", "data": {"message": "x", "retries": 0}}
    message["parts"] = [{"type": "text", "text": '{"resposta":"ok"}'}]
    mock = OpenCodeMock(message=message)
    assert await opencode(mock).complete(MESSAGES, json_schema=SCHEMA) == '{"resposta":"ok"}'


@pytest.mark.parametrize("error,code", [
    (None, "cli_error"),  # o erro gravado (modelo recusado pela conta)
    ({"name": "ProviderAuthError", "data": {"providerID": "openai", "message": "sem login"}}, "cli_not_logged_in"),
    ({"name": "APIError", "data": {"message": "limite", "statusCode": 429, "isRetryable": True}}, "cli_quota"),
])
async def test_opencode_erros(error, code):
    message = _load("opencode_error_model.json")
    if error is not None:
        message["info"]["error"] = error
    mock = OpenCodeMock(message=message)
    with pytest.raises(ProviderUnavailable) as err:
        await opencode(mock).complete(MESSAGES)
    assert err.value.code == code
    if error is None:
        assert "not supported" in str(err.value)
    assert mock.paths("DELETE")


async def test_opencode_cancelamento_interrompe_e_apaga_a_sessao():
    events = FIXTURES / "opencode_abort_events.txt"
    sid = _session_id(events)
    first_delta = next(i for i, c in enumerate(_sse(events)) if b"message.part.delta" in c)
    mock = OpenCodeMock(events=events, session_id=sid, hang_after=first_delta + 2)
    cancel = asyncio.Event()
    pieces = []
    async for piece in opencode(mock).stream_chat(MESSAGES, cancel=cancel):
        pieces.append(piece)
        cancel.set()
    assert pieces == ["um"]
    assert f"/session/{sid}/abort" in mock.paths("POST")
    assert f"/session/{sid}" in mock.paths("DELETE")


async def test_opencode_tempo_esgotado():
    events = FIXTURES / "opencode_stream_events.txt"
    mock = OpenCodeMock(events=events, session_id=_session_id(events), hang_after=3)
    with pytest.raises(ProviderUnavailable) as err:
        await collect(opencode(mock, stream_timeout=0.5).stream_chat(MESSAGES))
    assert err.value.code == "cli_timeout"
    assert mock.paths("DELETE")


def test_opencode_eventos_de_raciocinio_nao_viram_texto():
    state = EventStream("ses_1")

    def ev(kind: str, **props) -> str:
        return json.dumps({"type": kind, "properties": {"sessionID": "ses_1", **props}})

    assert state.feed(ev("message.updated", info={"id": "msg_a", "role": "assistant"})) == []
    assert state.feed(ev("message.part.delta", messageID="msg_a", partID="prt_r", field="text", delta="pensando")) == []
    assert state.feed(ev("message.part.updated", part={"id": "prt_r", "messageID": "msg_a", "type": "reasoning"})) == []
    assert state.feed(ev("message.part.delta", messageID="msg_a", partID="prt_t", field="text", delta="Olá")) == []
    assert state.feed(ev("message.part.updated", part={"id": "prt_t", "messageID": "msg_a", "type": "text"})) == ["Olá"]
    assert state.feed(ev("message.part.delta", messageID="msg_a", partID="prt_t", field="text", delta="!")) == ["!"]
    other = json.dumps({"type": "message.part.delta", "properties": {"sessionID": "ses_2", "partID": "prt_t",
                                                                      "field": "text", "delta": "x"}})
    assert state.feed(other) == []
    state.feed(ev("session.idle"))
    assert state.idle


async def test_opencode_health_confere_o_login_do_provedor_do_modelo():
    mock = OpenCodeMock()
    health = await opencode(mock, model="openai/gpt-5.6-terra").health()
    assert health["ready"] is True and health["label"] == "OpenCode · openai/gpt-5.6-terra"
    mock.connected = ["nvidia"]
    health = await opencode(mock, model="openai/gpt-5.6-terra").health()
    assert health["ready"] is False and health["code"] == "cli_not_logged_in"


async def test_opencode_modelo_em_formato_errado():
    with pytest.raises(ProviderUnavailable) as err:
        await opencode(OpenCodeMock(), model="sem-barra").complete(MESSAGES)
    assert err.value.code == "cli_error"


def test_configuracao_do_servidor_nega_tudo():
    agent = server_config()["agent"][AGENT]
    assert agent["permission"] == {"*": "deny", "StructuredOutput": "allow"}
    assert agent["mode"] == "primary" and agent["prompt"]


async def test_servidor_opencode_isolado_com_senha_e_encerrado(fake_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_VERSION", "1.19.6")
    spawned = Spawned()
    server = OpenCodeServer(command=FAKE_CLI, popen=spawned, ready_timeout=30)
    endpoint = await server.ensure()
    try:
        rec = json.loads(fake_env.read_text(encoding="utf-8"))
        argv = rec["argv"]
        assert argv[:2] == ["serve", "--pure"]
        assert argv[argv.index("--hostname") + 1] == "127.0.0.1"
        assert endpoint.base_url == f"http://127.0.0.1:{argv[argv.index('--port') + 1]}"
        assert rec["cwd_entries"] == [] and not _inside(Path(rec["cwd"]), APP_ROOT)
        env = rec["env"]
        assert "HENDURAN_TOKEN" not in env
        assert env["OPENCODE_SERVER_PASSWORD"] == endpoint.password and len(endpoint.password) >= 20
        assert env["OPENCODE_DISABLE_CLAUDE_CODE"] == "1"
        config = json.loads(env["OPENCODE_CONFIG_CONTENT"])
        assert config["agent"][AGENT]["permission"]["*"] == "deny"
        async with httpx.AsyncClient() as client:
            assert (await client.get(f"{endpoint.base_url}/global/health")).status_code == 401
            ok = await client.get(f"{endpoint.base_url}/global/health", auth=("opencode", endpoint.password))
            assert ok.status_code == 200
        assert await server.ensure() == endpoint  # reaproveita o servidor vivo
        work = server.work
        assert work is not None
    finally:
        await server.stop()
    assert spawned.procs and all(p.poll() is not None for p in spawned.procs)
    assert not work.root.exists()


async def test_servidor_opencode_ausente_e_antigo(fake_env, monkeypatch, tmp_path):
    missing = OpenCodeProvider(server=OpenCodeServer(command=[str(tmp_path / "nao-existe" / "opencode.exe")]))
    with pytest.raises(ProviderUnavailable) as err:
        await missing.complete(MESSAGES)
    assert err.value.code == "cli_not_found"
    health = await missing.health()
    assert health["ready"] is False and health["code"] == "cli_not_found"
    monkeypatch.setenv("FAKE_CLI_VERSION", "1.2.0")
    old = OpenCodeProvider(server=OpenCodeServer(command=FAKE_CLI))
    with pytest.raises(ProviderUnavailable) as err:
        await collect(old.stream_chat(MESSAGES))
    assert err.value.code == "cli_outdated"
