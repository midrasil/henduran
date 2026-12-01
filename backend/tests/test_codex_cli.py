"""Contrato do provedor pelo Codex CLI (ADR-081, rodada 3), sem rede.

As saídas em ``tests/fixtures/cli/codex_*`` foram gravadas em 2026-12-01 com o Codex 0.170.0, numa
pasta vazia, com a mesma linha de comando do provedor: "Responda apenas com a palavra: ok", um JSON
simples com ``--output-schema``, um pedido para listar e ler arquivos (``codex_no_tools.jsonl``: o
modelo responde que não tem ferramentas, com 86 tokens de entrada), sem login (``CODEX_HOME`` vazio;
identificadores de requisição zerados) e um modelo inexistente. ``codex_models.json`` é um recorte do
``codex debug models`` (instruções do Codex cortadas) e ``codex_prompt_input_sem_ferramentas.json`` a
saída do ``codex debug prompt-input`` com a configuração do provedor. O CLI é imitado por
``tests/fake_cli.py`` (processos de verdade).
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

import pytest

from henduran.ai.llm_client import LAST_USAGE
from henduran.providers.base import ProviderUnavailable
from henduran.providers.cli_common import resolve_binary
from henduran.providers.codex_cli import (
    EXEC_FLAGS,
    NPM_EXE_GLOBS,
    SAFE_CONFIG,
    CodexCliProvider,
    CodexEventParser,
    listed_models,
    parse_catalog,
    parse_login,
    prompt_tools,
    safe_catalog_entry,
)
from henduran.settings import validate_cli_model

from .test_cli_providers import (  # noqa: F401 — fake_env é fixture
    APP_ROOT,
    FAKE_CLI,
    FIXTURES,
    MESSAGES,
    SCHEMA,
    SYSTEM,
    Spawned,
    _inside,
    collect,
    fake_env,
)

CODEX_VERSION = "codex-cli 0.170.0"


@pytest.fixture
def codex_env(fake_env, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_CLI_VERSION", CODEX_VERSION)
    return fake_env


def codex(**kwargs) -> CodexCliProvider:
    return CodexCliProvider(command=FAKE_CLI, **kwargs)


def _config(argv: list[str]) -> list[str]:
    return [argv[i + 1] for i, arg in enumerate(argv[:-1]) if arg == "-c"]


def _record(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


async def test_linha_de_comando_sem_ferramentas_e_pasta_temporaria(codex_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "codex_stream_ok.jsonl"))
    provider = codex(model="gpt-5.6-luna")
    pieces = await collect(provider.stream_chat(MESSAGES))
    assert pieces == ["ok"]
    rec = _record(codex_env)
    argv = rec["argv"]
    assert argv[:len(EXEC_FLAGS)] == list(EXEC_FLAGS)
    for flag in ("--json", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules"):
        assert flag in argv
    assert argv[argv.index("--sandbox") + 1] == "read-only"
    assert argv[argv.index("--model") + 1] == "gpt-5.6-luna"
    assert argv[-1] == "-"  # a conversa vem pela stdin
    config = _config(argv)
    for item in SAFE_CONFIG:
        assert item in config
    for feature in ("shell_tool", "unified_exec", "apps", "plugins", "multi_agent", "multi_agent_v2", "view_image",
                    "browser_use", "computer_use", "hooks", "memories"):
        assert f"features.{feature}=false" in config
    assert 'web_search="disabled"' in config and 'approval_policy="never"' in config
    joined = " ".join(argv)
    for forbidden in ("--dangerously-bypass-approvals-and-sandbox", "--full-auto", "--approve-for-me", "--add-dir",
                      "--enable", "--trust", "--profile", "danger-full-access", "workspace-write", "resume",
                      "--output-last-message", "--worktree", "--output-schema"):
        assert forbidden not in joined
    # Catálogo próprio: só o modelo escolhido, sem shell, apply_patch, modo "só código", busca nem subagentes.
    catalog = rec["codex"]["catalog"]["models"]
    assert [m["slug"] for m in catalog] == ["gpt-5.6-luna"]
    entry = catalog[0]
    assert entry["shell_type"] == "disabled" and entry["experimental_supported_tools"] == []
    for key in ("apply_patch_tool_type", "web_search_tool_type", "tool_mode", "multi_agent_version"):
        assert key not in entry
    assert entry["supports_search_tool"] is False
    # Pasta temporária vazia, fora do app; sistema e catálogo por arquivo fora dela; a conversa pela stdin.
    cwd = Path(rec["cwd"])
    assert rec["cwd_entries"] == [] and not _inside(cwd, APP_ROOT) and not cwd.exists()
    for key in ("model_instructions_file", "model_catalog_json"):
        value = next(c for c in config if c.startswith(key + "="))
        assert not _inside(Path(json.loads(value.partition("=")[2])), cwd)
    assert rec["system"] == SYSTEM
    assert rec["stdin"] == "Responda só: ok"
    assert SYSTEM not in joined and "Responda só" not in joined
    assert "HENDURAN_TOKEN" not in rec["env"]
    assert provider.last_usage == {"prompt_tokens": 34, "completion_tokens": 5}
    # A conferência antes de usar: mesma configuração, num CODEX_HOME vazio e temporário.
    debug = _record(Path(os.environ["FAKE_CLI_RECORD_DEBUG"]))
    assert debug["argv"][:2] == ["debug", "prompt-input"]
    assert 'model="gpt-5.6-luna"' in _config(debug["argv"])
    for item in SAFE_CONFIG:
        assert item in _config(debug["argv"])
    home = Path(debug["codex_home"])
    assert "henduran-cli-" in str(home) and not _inside(home, APP_ROOT) and not home.exists()
    assert debug["codex"]["instructions"] == SYSTEM


async def test_complete_com_esquema_devolve_o_json_e_mede_tokens(codex_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "codex_json_ok.jsonl"))
    provider = codex(model="gpt-5.6-sol", agent_model="gpt-5.6-luna")
    LAST_USAGE.set(None)
    raw = await provider.complete(MESSAGES, json_schema=SCHEMA)
    assert json.loads(raw) == {"cor": "azul", "n": 2}
    rec = _record(codex_env)
    assert rec["codex"]["schema"] == SCHEMA
    schema_file = Path(rec["argv"][rec["argv"].index("--output-schema") + 1])
    assert not _inside(schema_file, Path(rec["cwd"]))
    assert rec["argv"][rec["argv"].index("--model") + 1] == "gpt-5.6-luna"  # modelo dos agentes
    assert LAST_USAGE.get() == {"prompt_tokens": 90, "completion_tokens": 20}


def test_parser_le_as_saidas_gravadas():
    parser = CodexEventParser()
    lines = (FIXTURES / "codex_stream_ok.jsonl").read_text(encoding="utf-8").splitlines()
    assert [p for line in lines if (p := parser.feed(line))] == ["ok"]
    assert parser.problem() is None and parser.completed and parser.final_text() == "ok"
    assert parser.usage() == (34, 5)
    assert parser.feed("não é json") is None
    # O pedido para listar e ler arquivos, com tudo desligado: só uma mensagem, nenhum item de ferramenta.
    parser = CodexEventParser()
    for line in (FIXTURES / "codex_no_tools.jsonl").read_text(encoding="utf-8").splitlines():
        parser.feed(line)
    assert parser.forbidden is None and "Não tenho ferramentas" in parser.final_text()
    assert parser.usage() == (86, 78)


def test_parser_texto_crescendo_e_mais_de_uma_mensagem():
    parser = CodexEventParser()

    def item(kind: str, text: str, item_id: str = "item_0") -> str:
        return json.dumps({"type": kind, "item": {"id": item_id, "type": "agent_message", "text": text}})

    assert parser.feed(item("item.started", "")) is None
    assert parser.feed(item("item.updated", "Olá")) == "Olá"
    assert parser.feed(item("item.updated", "Olá, mundo")) == ", mundo"
    assert parser.feed(item("item.completed", "Olá, mundo")) is None
    assert parser.feed(item("item.completed", "Segunda.", "item_1")) == "\n\nSegunda."
    reasoning = json.dumps({"type": "item.completed", "item": {"id": "r", "type": "reasoning", "text": "x"}})
    assert parser.feed(reasoning) is None
    assert parser.forbidden is None and parser.final_text() == "Segunda."


@pytest.mark.parametrize("item_type", ["command_execution", "file_change", "mcp_tool_call", "web_search", "todo_list"])
def test_parser_marca_uso_de_ferramenta(item_type):
    parser = CodexEventParser()
    parser.feed(json.dumps({"type": "item.started", "item": {"id": "item_1", "type": item_type}}))
    assert parser.forbidden == item_type


async def test_uso_de_ferramenta_encerra_o_processo(codex_env, monkeypatch, tmp_path):
    lines = [
        {"type": "thread.started", "thread_id": "t"},
        {"type": "turn.started"},
        {"type": "item.started", "item": {"id": "item_0", "type": "command_execution", "command": "dir",
                                          "status": "in_progress"}},
    ]
    fixture = tmp_path / "ferramenta.jsonl"
    fixture.write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(fixture))
    monkeypatch.setenv("FAKE_CLI_SLEEP", "60")
    spawned = Spawned()
    provider = CodexCliProvider(command=FAKE_CLI, popen=spawned)
    started = time.monotonic()
    with pytest.raises(ProviderUnavailable) as err:
        await collect(provider.stream_chat(MESSAGES))
    assert err.value.code == "cli_error" and "command_execution" in str(err.value)
    assert time.monotonic() - started < 20
    assert spawned.procs and all(p.poll() is not None for p in spawned.procs)


async def test_recusa_se_a_conferencia_mostrar_ferramentas(codex_env, monkeypatch, tmp_path):
    with_tools = [{"type": "additional_tools", "role": "developer", "tools": [
        {"type": "namespace", "name": "functions", "tools": [{"type": "custom", "name": "exec"}]}]}]
    path = tmp_path / "com-ferramentas.json"
    path.write_text(json.dumps(with_tools), encoding="utf-8")
    monkeypatch.setenv("FAKE_CLI_PROMPT_INPUT", str(path))
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "codex_stream_ok.jsonl"))
    with pytest.raises(ProviderUnavailable) as err:
        await codex().complete(MESSAGES)
    assert err.value.code == "cli_error" and "exec" in str(err.value)
    assert not codex_env.exists()  # o codex exec nem chegou a rodar
    recorded = json.loads((FIXTURES / "codex_prompt_input_sem_ferramentas.json").read_text(encoding="utf-8"))
    assert prompt_tools(recorded) == []


async def test_conferencia_uma_vez_por_modelo(codex_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "codex_stream_ok.jsonl"))
    provider = codex(model="gpt-5.6-sol")
    debug = Path(os.environ["FAKE_CLI_RECORD_DEBUG"])
    await provider.complete(MESSAGES)
    assert debug.exists()
    debug.unlink()
    await provider.complete(MESSAGES)
    assert not debug.exists()


async def test_modelo_padrao_e_modelo_desconhecido(codex_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "codex_stream_ok.jsonl"))
    await codex().complete(MESSAGES)
    rec = _record(codex_env)
    assert rec["argv"][rec["argv"].index("--model") + 1] == "gpt-5.6-sol"  # o primeiro da lista do Codex
    assert codex().label == "Codex · modelo padrão"
    await codex(model="gpt-novo").complete(MESSAGES)
    entry = _record(codex_env)["codex"]["catalog"]["models"][0]
    assert entry["slug"] == "gpt-novo" and entry["shell_type"] == "disabled" and "tool_mode" not in entry


def test_catalogo_seguro_e_lista_de_modelos():
    catalog = parse_catalog((FIXTURES / "codex_models.json").read_text(encoding="utf-8"))
    assert catalog and listed_models(catalog) == ["gpt-5.6-sol", "gpt-5.6-luna"]  # o oculto fica de fora
    original = next(m for m in catalog if m["slug"] == "gpt-5.6-sol")
    assert original["tool_mode"] == "code_mode_only" and original["shell_type"] == "unified_exec"
    safe = safe_catalog_entry(original, "gpt-5.6-sol")
    assert safe["shell_type"] == "disabled" and "tool_mode" not in safe and "apply_patch_tool_type" not in safe
    assert original["tool_mode"] == "code_mode_only"  # a entrada original não muda
    assert parse_catalog("não é json") is None


def test_estado_do_login_sem_dados_pessoais():
    assert parse_login("Logged in using ChatGPT") == (True, "conta ChatGPT")
    assert parse_login("Logged in using an API key - sk-proj-***abcd") == (True, "chave de API")
    assert parse_login("Not logged in") == (False, None)
    assert parse_login("") == (None, None)


async def test_sem_login(codex_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_LOGIN", "Not logged in")
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "codex_stream_ok.jsonl"))
    with pytest.raises(ProviderUnavailable) as err:
        await collect(codex().stream_chat(MESSAGES))
    assert err.value.code == "cli_not_logged_in"
    assert not codex_env.exists()  # recusado antes de chamar o modelo
    health = await codex().health()
    assert health["ready"] is False and health["code"] == "cli_not_logged_in"
    # O login caiu depois da conferência: o 401 do próprio exec (saída gravada).
    monkeypatch.setenv("FAKE_CLI_LOGIN", "Logged in using ChatGPT")
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "codex_not_logged_in.jsonl"))
    monkeypatch.setenv("FAKE_CLI_EXIT", "1")
    with pytest.raises(ProviderUnavailable) as err:
        await codex().complete(MESSAGES, json_schema=SCHEMA)
    assert err.value.code == "cli_not_logged_in"


async def test_modelo_recusado_e_cota(codex_env, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "codex_model_error.jsonl"))
    monkeypatch.setenv("FAKE_CLI_EXIT", "1")
    with pytest.raises(ProviderUnavailable) as err:
        await codex(model="gpt-inexistente-123").complete(MESSAGES)
    assert err.value.code == "cli_error" and "not supported" in str(err.value)
    quota = tmp_path / "cota.jsonl"
    failed = {"type": "turn.failed", "error": {"message": "You have hit your usage limit. Try again later."}}
    quota.write_text(json.dumps(failed), encoding="utf-8")
    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(quota))
    with pytest.raises(ProviderUnavailable) as err:
        await collect(codex().stream_chat(MESSAGES))
    assert err.value.code == "cli_quota"


async def test_ausente_antigo_e_saida_sem_resultado(codex_env, monkeypatch, tmp_path):
    missing = CodexCliProvider(command=[str(tmp_path / "nao-existe" / "codex.exe")])
    with pytest.raises(ProviderUnavailable) as err:
        await collect(missing.stream_chat(MESSAGES))
    assert err.value.code == "cli_not_found"
    monkeypatch.setenv("HENDURAN_CODEX_BIN", str(tmp_path / "nao-existe.exe"))
    health = await CodexCliProvider().health()
    assert health["ready"] is False and health["code"] == "cli_not_found"
    monkeypatch.setenv("FAKE_CLI_VERSION", "codex-cli 0.150.2")
    with pytest.raises(ProviderUnavailable) as err:
        await codex().complete(MESSAGES)
    assert err.value.code == "cli_outdated"
    monkeypatch.setenv("FAKE_CLI_VERSION", CODEX_VERSION)
    monkeypatch.setenv("FAKE_CLI_EXIT", "2")
    monkeypatch.setenv("FAKE_CLI_STDERR", "error: unexpected argument '--algo'\n")
    with pytest.raises(ProviderUnavailable) as err:
        await codex().complete(MESSAGES)
    assert err.value.code == "cli_error" and "--algo" in str(err.value)


async def test_health_pronto(codex_env):
    health = await codex(model="gpt-5.6-sol").health()
    assert health["ready"] is True and health["version"] == "0.170.0" and health["name"] == "cli-codex"
    assert health["label"] == "Codex · gpt-5.6-sol"


async def test_tempo_esgotado_e_cancelamento_encerram_o_processo(codex_env, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_SLEEP", "60")
    spawned = Spawned()
    provider = CodexCliProvider(command=FAKE_CLI, popen=spawned, stream_timeout=1.0)
    with pytest.raises(ProviderUnavailable) as err:
        await collect(provider.stream_chat(MESSAGES))
    assert err.value.code == "cli_timeout"
    assert spawned.procs and all(p.poll() is not None for p in spawned.procs)

    monkeypatch.setenv("FAKE_CLI_FIXTURE", str(FIXTURES / "codex_stream_ok.jsonl"))
    spawned = Spawned()
    provider = CodexCliProvider(command=FAKE_CLI, popen=spawned)
    cancel = asyncio.Event()
    pieces = []
    started = time.monotonic()
    async for piece in provider.stream_chat(MESSAGES, cancel=cancel):
        pieces.append(piece)
        cancel.set()
    assert pieces == ["ok"] and time.monotonic() - started < 20
    assert spawned.procs and all(p.poll() is not None for p in spawned.procs)

    spawned = Spawned()
    provider = CodexCliProvider(command=FAKE_CLI, popen=spawned)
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


def test_binario_do_npm(monkeypatch, tmp_path):
    shim = tmp_path / "codex.cmd"
    shim.write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setenv("HENDURAN_CODEX_BIN", str(shim))
    assert resolve_binary("codex", "HENDURAN_CODEX_BIN", npm_globs=NPM_EXE_GLOBS) is None
    exe = tmp_path / "node_modules" / "@openai" / "codex" / "vendor" / "x86_64-pc-windows-msvc" / "codex" / "codex.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert resolve_binary("codex", "HENDURAN_CODEX_BIN", npm_globs=NPM_EXE_GLOBS) == str(exe)


def test_nome_de_modelo_validado():
    assert validate_cli_model(" gpt-5.6-sol ", "cli-codex") == "gpt-5.6-sol"
    assert validate_cli_model("", "cli-codex") is None
    for bad in ("-c", "--dangerously-bypass-approvals-and-sandbox", "gpt 5", "a\x00b"):
        with pytest.raises(ValueError):
            validate_cli_model(bad, "cli-codex")
