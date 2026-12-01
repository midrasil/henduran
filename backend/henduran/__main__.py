"""Ponto de entrada: ``python -m henduran [--port N]``.

- Escuta somente em ``127.0.0.1`` (ADR-072).
- Exige o token de acesso em ``HENDURAN_TOKEN``; sem ele, recusa iniciar.
- **Onde o Narrador roda** é escolha do jogador na tela Modelos (``ProviderRouter``; gravada nas
  preferências, padrão ``local``). ``HENDURAN_PROVIDER=fake|local|cli-claude|cli-opencode|cli-codex`` é só
  **sobreposição** para desenvolvimento e testes: quando definida, prevalece sobre a escolha gravada
  e trava a troca pela tela. Com ela, os provedores por CLI (ADR-081) usam ``HENDURAN_CLI_MODEL``
  (modelo do Narrador; no OpenCode, ``provedor/modelo``) e ``HENDURAN_CLI_AGENT_MODEL`` (modelo das
  respostas completas: agentes internos, propostas, preenchimento; padrão: o mesmo do Narrador).
  Com ``fake``, ``HENDURAN_FAKE_PROPOSE=1`` faz toda resposta terminar com a marcação
  ``[[propor_cena]]`` (para testar à mão a proposta de Cena do Aduran).
- ``HENDURAN_LOG_LEVEL`` (padrão ``INFO``) é o nível dos logs ``henduran.*`` na stderr (o
  ``uvicorn`` continua em ``warning``).
- Ao iniciar, apaga as pastas temporárias ``henduran-opencode-*`` e ``henduran-cli-*`` deixadas
  por uma queda do serviço (só as que nenhum processo usa).
- ``HENDURAN_DATA_DIR`` troca a pasta de dados (padrão ``%LOCALAPPDATA%\\Henduran``).
- Quando o servidor está pronto, imprime no stdout uma linha JSON
  ``{"event": "ready", "port": N}``, lida pelo shell Tauri.
- Na inicialização, abre o banco do app (``<dados>\\henduran.db``) e aplica as
  migrações; se falharem, o serviço não inicia (código 4) e explica o motivo.
- Cria os armazenamentos de Jornadas e de Mundos (ADR-075), mas **não abre**
  nenhuma Jornada na inicialização; a Jornada aberta pela API é fechada ao sair.
- Ao sair (inclusive por ``KeyboardInterrupt``), para o motor de IA e fecha o banco.
"""

from __future__ import annotations

import argparse
import asyncio
import atexit
import json
import logging
import os
import socket
import sqlite3
import sys

import uvicorn

from henduran.ai.engine import EngineManager
from henduran.ai.modelhub import ModelHub
from henduran.ai.skills import SkillManager
from henduran.api.app import create_app
from henduran.db import Database, DatabaseError, open_app_database
from henduran.paths import DataPaths
from henduran.providers.base import NarratorProvider
from henduran.providers.cli_common import clean_stale_workdirs
from henduran.providers.fake import FakeNarratorProvider
from henduran.providers.router import ProviderRouter
from henduran.settings import SettingsStore
from henduran.storage import JourneyStore, WorldStore

HOST = "127.0.0.1"
TOKEN_ENV = "HENDURAN_TOKEN"
PROVIDER_ENV = "HENDURAN_PROVIDER"
FAKE_PROPOSE_ENV = "HENDURAN_FAKE_PROPOSE"
CLI_MODEL_ENV = "HENDURAN_CLI_MODEL"
CLI_AGENT_MODEL_ENV = "HENDURAN_CLI_AGENT_MODEL"
LOG_LEVEL_ENV = "HENDURAN_LOG_LEVEL"
PROVIDERS = ("fake", "local", "cli-claude", "cli-opencode", "cli-codex")
EXIT_MISSING_TOKEN = 2
EXIT_BAD_PROVIDER = 3
EXIT_DATABASE = 4


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="henduran", description="Serviço local do Henduran.")
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Porta local (padrão: 0, escolhe uma porta livre).",
    )
    return parser.parse_args(argv)


def bind_socket(port: int) -> socket.socket:
    """Abre o socket de escuta somente em loopback."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        # Impede que outro processo reutilize a mesma porta ao mesmo tempo (Windows).
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((HOST, port))
        sock.listen(128)
    except OSError:
        sock.close()
        raise
    return sock


def build_components(
    provider_name: str | None, paths: DataPaths, database: Database
) -> tuple[ProviderRouter, EngineManager, ModelHub, JourneyStore, WorldStore, SkillManager]:
    """Monta os componentes. ``provider_name`` é a sobreposição de ``HENDURAN_PROVIDER`` (``None`` = a escolha gravada)."""
    settings = SettingsStore(database, legacy_file=paths.settings_file)
    engine = EngineManager(paths, settings)
    fake = None
    if provider_name == "fake":
        fake = FakeNarratorProvider(propose=os.environ.get(FAKE_PROPOSE_ENV, "") == "1")
    provider = ProviderRouter(
        engine, settings, override=provider_name, fake=fake,
        override_models=(os.environ.get(CLI_MODEL_ENV), os.environ.get(CLI_AGENT_MODEL_ENV)),
    )
    hub = ModelHub(paths, settings, engine=engine)
    worlds = WorldStore(paths)
    journeys = JourneyStore(paths, worlds, settings)
    skills = SkillManager(paths, settings)
    return provider, engine, hub, journeys, worlds, skills


def setup_logging() -> None:
    """Logs ``henduran.*`` na stderr, no nível de ``HENDURAN_LOG_LEVEL`` (padrão ``INFO``)."""
    raw = os.environ.get(LOG_LEVEL_ENV, "").strip().upper() or "INFO"
    level = logging.getLevelName(raw)
    if not isinstance(level, int):
        print(f"henduran: {LOG_LEVEL_ENV}={raw!r} não é um nível válido; usando INFO.", file=sys.stderr)
        level = logging.INFO
    logger = logging.getLogger("henduran")
    logger.setLevel(level)
    if not any(getattr(h, "_henduran", False) for h in logger.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S"))
        handler._henduran = True  # type: ignore[attr-defined]
        logger.addHandler(handler)
    logger.propagate = False


async def serve(
    sock: socket.socket,
    token: str,
    provider: NarratorProvider,
    engine: EngineManager,
    hub: ModelHub | None = None,
    database: Database | None = None,
    journeys: JourneyStore | None = None,
    worlds: WorldStore | None = None,
    skills: SkillManager | None = None,
) -> None:
    app = create_app(
        provider, token, engine=engine, hub=hub, database=database, journeys=journeys, worlds=worlds,
        skills=skills,
    )
    config = uvicorn.Config(app, log_level="warning", access_log=False, lifespan="off")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve(sockets=[sock]))
    try:
        while not server.started:
            if task.done():
                await task  # propaga a falha de inicialização
                return
            await asyncio.sleep(0.01)
        port = sock.getsockname()[1]
        if provider.name == "local":
            engine.request_start_if_configured()
        print(json.dumps({"event": "ready", "port": port}), flush=True)
        await task
    finally:
        session = getattr(app.state, "session", None)
        if session is not None:
            try:
                await asyncio.to_thread(session.close)  # fecha a Jornada aberta (libera o bloqueio)
            except Exception as exc:  # noqa: BLE001 — o encerramento continua
                print(f"henduran: falha ao fechar a Jornada aberta: {exc}", file=sys.stderr)
        if hub is not None:
            await hub.shutdown()  # o .part fica para retomar depois
        close = getattr(provider, "aclose", None)
        if close is not None:
            try:
                await close()  # provedores por CLI: para o servidor do OpenCode
            except Exception as exc:  # noqa: BLE001 — o encerramento continua
                print(f"henduran: falha ao fechar o provedor: {exc}", file=sys.stderr)
        await engine.stop()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    token = os.environ.get(TOKEN_ENV, "")
    if not token:
        print(
            f"henduran: a variável de ambiente {TOKEN_ENV} é obrigatória; o serviço não foi iniciado.",
            file=sys.stderr,
        )
        return EXIT_MISSING_TOKEN
    provider_name = os.environ.get(PROVIDER_ENV, "").strip().lower() or None
    if provider_name is not None and provider_name not in PROVIDERS:
        print(
            f"henduran: {PROVIDER_ENV} deve ser um de {', '.join(PROVIDERS)}; recebido {provider_name!r}.",
            file=sys.stderr,
        )
        return EXIT_BAD_PROVIDER
    setup_logging()
    paths = DataPaths.from_env().ensure()
    removed = clean_stale_workdirs()
    if removed:
        logging.getLogger("henduran").info("pastas temporárias antigas apagadas: %d", removed)
    try:
        database, _ = open_app_database(paths.database_file)
    except (DatabaseError, sqlite3.Error, OSError) as exc:
        code = getattr(exc, "code", "banco_inacessivel")
        print(
            f"henduran: não foi possível preparar o banco de dados ({code}): {exc} O serviço não foi iniciado.",
            file=sys.stderr,
        )
        return EXIT_DATABASE
    if database.recovered:
        name = database.recovered_from.name if database.recovered_from else "?"
        print(
            f"henduran: o banco de dados estava corrompido; o arquivo foi preservado como {name} "
            "e um banco novo foi criado.",
            file=sys.stderr,
        )
    try:
        provider, engine, hub, journeys, worlds, skills = build_components(provider_name, paths, database)
        # Recuo: se o laço não chegar ao finally (saída abrupta do interpretador), ainda para o motor.
        atexit.register(engine.stop_now)
        atexit.register(provider.stop_now)
        sock = bind_socket(args.port)
        try:
            asyncio.run(serve(sock, token, provider, engine, hub, database, journeys, worlds, skills))
        except KeyboardInterrupt:
            pass
        finally:
            engine.stop_now()
            sock.close()
    except KeyboardInterrupt:
        pass
    finally:
        database.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
