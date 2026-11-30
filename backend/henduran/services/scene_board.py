"""Atualização do Quadro da Cena em segundo plano (ADR-078, itens 2 e 3; fatia 1).

Depois de cada resposta **concluída** do Narrador da Cena (abertura da Cena, responder, regenerar
e continuar; ``services/narration.py``), :func:`schedule` cria uma tarefa que pede ao extrator
(:mod:`henduran.narrative.board`, executado por :func:`henduran.services.fill.run_fill`) as
mudanças do Quadro, e o motor valida e grava. A resposta do Narrador nunca espera nem depende
disso:

- **Falha do extrator** (provedor indisponível, tempo esgotado, propostas recusadas, erro de
  banco): o Quadro anterior fica, e o motivo vai para o log.
- **Uma atualização por Cena por vez**: a tarefa nova espera a anterior da mesma Cena terminar.
- **Próxima resposta**: :func:`wait_pending` espera a atualização pendente até
  :data:`BOARD_WAIT_S` segundos; depois a resposta segue com o Quadro disponível.
- **Atualização velha**: antes de gravar, o motor confere que a Jornada continua aberta, a Cena
  continua aberta, a mensagem continua ``concluida`` com o mesmo texto e na mesma versão
  (:func:`invalidate`, ao regenerar) e o Quadro não mudou desde a leitura (``revision``). Se
  algo mudou, a atualização é descartada.
- **Desfazer**: a primeira atualização feita por uma resposta guarda o estado anterior em
  ``scene_board_undo``; ao regenerar essa resposta, :func:`restore_for` volta a ele e o
  extrator roda de novo sobre a resposta nova.

:data:`BOARD_EVERY_N_TURNS` permite atualizar a cada N respostas (hoje, a cada uma).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from henduran.db.connection import DatabaseError, utc_now_iso
from henduran.narrative import scene as engine
from henduran.narrative.periods import PERIOD_LABELS
from henduran.providers.base import NarratorProvider, ProviderUnavailable
from henduran.storage import places as place_store
from henduran.storage import scene_board as board_store
from henduran.storage import scenes as store
from henduran.storage.errors import StorageError
from henduran.storage.journeys import OpenJourney

log = logging.getLogger("henduran.services.scene_board")

BOARD_EVERY_N_TURNS = 1  # atualiza o Quadro a cada N respostas concluídas do Narrador da Cena
BOARD_WAIT_S = 5.0  # quanto a próxima resposta espera uma atualização pendente
BOARD_TIMEOUT_S = 120.0  # tempo limite do extrator (todas as tentativas)

# Última atualização agendada por (Jornada, Cena); tarefas vivas (referência forte); versão das mensagens.
_latest: dict[tuple[str, int], asyncio.Task[Any]] = {}
_running: set[asyncio.Task[Any]] = set()
_versions: dict[tuple[str, int], int] = {}


# ------------------------------------------------------------------ leitura
def current_board(journey: OpenJourney, scene: dict[str, Any] | None) -> dict[str, Any] | None:
    """O Quadro da Cena: o gravado ou, numa Cena aberta antes da 0008, o inicial (sem gravar)."""
    if scene is None or scene.get("id") is None:
        return None
    board = board_store.load_board(journey.db, int(scene["id"]))
    if board is not None:
        return board
    names = engine.place_names(journey.world_content(), place_store.journey_places(journey.db))
    return board_store.initial_board(
        scene_id=int(scene["id"]),
        player_name=board_store.player_name(journey.db),
        participants=scene.get("participants") or [],
        place=names.get(scene.get("place_id") or ""),
        moment=PERIOD_LABELS.get(scene.get("day_period") or "", scene.get("day_period")),
    )


def board_before(journey: OpenJourney, scene: dict[str, Any] | None, message_id: int) -> dict[str, Any] | None:
    """O Quadro como estava antes da resposta ``message_id`` (para regenerá-la com o mesmo contexto)."""
    board = current_board(journey, scene)
    if board is None or board.get("message_id") != message_id:
        return board
    undo = board_store.load_undo(journey.db, int(board["scene_id"]))
    if undo is None or undo["message_id"] != message_id:
        return board
    return {**board, **undo["data"]}


def board_view(journey: OpenJourney) -> dict[str, Any]:
    """``{scene_id, board}`` da Cena aberta (``None`` e ``None`` Fora de Cena)."""
    scene = store.open_scene(journey.db)
    board = current_board(journey, scene)
    return {"scene_id": None if scene is None else scene["id"], "board": board_store.public_board(board)}


# ------------------------------------------------------------------ versões e desfazer
def invalidate(journey: OpenJourney, message_id: int) -> None:
    """A mensagem mudou de texto (regenerar): atualizações pendentes sobre ela são descartadas."""
    key = (journey.id, message_id)
    _versions[key] = _versions.get(key, 0) + 1


def restore_for(journey: OpenJourney, scene_id: int, message_id: int) -> bool:
    """Volta o Quadro ao estado anterior à resposta ``message_id``, se ela foi a última a atualizá-lo."""
    with journey.db.transaction() as tx:
        board = board_store.load_board(tx, scene_id)
        undo = board_store.load_undo(tx, scene_id)
        if board is None or undo is None or undo["message_id"] != message_id or board["message_id"] != message_id:
            return False
        board_store.write_board(tx, scene_id, undo["data"], now=utc_now_iso())
    return True


# ------------------------------------------------------------------ agendamento
def _key(journey: OpenJourney, scene_id: int) -> tuple[str, int]:
    return (journey.id, scene_id)


def _pending(journey: OpenJourney, scene_id: int) -> asyncio.Task[Any] | None:
    task = _latest.get(_key(journey, scene_id))
    if task is None or task.done():
        return None
    try:
        if task.get_loop() is not asyncio.get_running_loop():
            return None
    except RuntimeError:
        return None
    return task


async def wait_pending(journey: OpenJourney, scene_id: int | None, timeout: float | None = None) -> bool:
    """Espera a atualização pendente do Quadro da Cena até ``timeout`` s (padrão: :data:`BOARD_WAIT_S`).

    ``True`` se não ficou nada pendente. O tempo acabar não cancela a atualização.
    """
    if timeout is None:
        timeout = BOARD_WAIT_S
    if scene_id is None:
        return True
    task = _pending(journey, scene_id)
    if task is None:
        return True
    done, _ = await asyncio.wait({task}, timeout=timeout)  # não cancela a tarefa se o tempo acabar
    if not done:
        log.info("Quadro da Cena %s ainda atualizando; a resposta segue com o Quadro disponível", scene_id)
    return bool(done)


def due(journey: OpenJourney, scene_id: int) -> bool:
    """Se esta resposta deve atualizar o Quadro (a cada :data:`BOARD_EVERY_N_TURNS` respostas concluídas)."""
    if BOARD_EVERY_N_TURNS <= 1:
        return True
    with journey.db.transaction() as tx:
        row = tx.query_one(
            "SELECT COUNT(*) FROM messages WHERE channel = 'cena' AND scene_id = ? AND role = 'narrador' "
            "AND status = 'concluida'",
            (scene_id,),
        )
    return int(row[0]) % BOARD_EVERY_N_TURNS == 0


def schedule(
    provider: NarratorProvider, journey: OpenJourney, scene_id: int, message: dict[str, Any] | None
) -> asyncio.Task[Any] | None:
    """Agenda a atualização do Quadro pela resposta ``message`` (só ``concluida``, no canal da Cena)."""
    if (
        message is None
        or message.get("status") != store.STATUS_DONE
        or message.get("channel") != store.CHANNEL_SCENE
        or message.get("scene_id") != scene_id
    ):
        return None
    job = _Job(
        scene_id=scene_id,
        message_id=int(message["id"]),
        content=message["content"],
        version=_versions.get((journey.id, int(message["id"])), 0),
    )
    previous = _pending(journey, scene_id)
    task = asyncio.get_running_loop().create_task(_update(provider, journey, job, previous))
    key = _key(journey, scene_id)
    _latest[key] = task
    _running.add(task)

    def finished(t: asyncio.Task[Any]) -> None:
        _running.discard(t)
        if _latest.get(key) is t:
            del _latest[key]
        if not t.cancelled() and t.exception() is not None:  # _update já registra; só não deixa sem leitura
            log.error("atualização do Quadro terminou com erro: %r", t.exception())

    task.add_done_callback(finished)
    return task


@dataclass(frozen=True)
class _Job:
    scene_id: int
    message_id: int
    content: str
    version: int


@dataclass(frozen=True)
class _Inputs:
    board: dict[str, Any]
    player_text: str | None
    player_name: str | None
    participants: list[str]


def _read_inputs(journey: OpenJourney, job: _Job) -> _Inputs | None:
    """Lê o que o extrator precisa. Dentro de uma transação: fechar a Jornada espera o fim da leitura
    (uma leitura em segundo plano não pode correr junto com ``Database.close``)."""
    if journey.closed:
        return None
    with journey.db.transaction():
        return _read_inputs_locked(journey, job)


def _read_inputs_locked(journey: OpenJourney, job: _Job) -> _Inputs | None:
    if not _fresh(journey, job):
        return None
    scene = store.get_scene(journey.db, job.scene_id)
    if scene is None or scene.get("status") != "aberta":
        return None
    board = current_board(journey, scene)
    assert board is not None
    row = journey.db.query_one(
        "SELECT content FROM messages WHERE channel = 'cena' AND scene_id = ? AND role = 'jogador' "
        "AND status = 'concluida' AND id < ? ORDER BY id DESC LIMIT 1",
        (job.scene_id, job.message_id),
    )
    return _Inputs(
        board=board,
        player_text=None if row is None else row[0],
        player_name=board_store.player_name(journey.db),
        participants=list(scene.get("participants") or []),
    )


def _fresh(journey: OpenJourney, job: _Job, db: Any = None) -> bool:
    if _versions.get((journey.id, job.message_id), 0) != job.version:
        return False
    message = store.get_message(db or journey.db, job.message_id)
    return (
        message is not None
        and message["status"] == store.STATUS_DONE
        and message["scene_id"] == job.scene_id
        and message["content"] == job.content
    )


def _apply(journey: OpenJourney, job: _Job, base: dict[str, Any], new: dict[str, Any]) -> bool:
    """Grava o Quadro novo se nada mudou desde a leitura. ``False`` se a atualização ficou velha."""
    if journey.closed:
        return False
    with journey.db.transaction() as tx:
        if not _fresh(journey, job, tx):
            return False
        scene = store.get_scene(tx, job.scene_id)
        if scene is None or scene.get("status") != "aberta":
            return False
        stored = board_store.load_board(tx, job.scene_id)
        now = utc_now_iso()
        if stored is None:  # Cena aberta antes da 0008: grava primeiro o inicial
            if base.get("updated_at") is not None:
                return False
            board_store.write_board(tx, job.scene_id, base, now=now)
            stored = board_store.load_board(tx, job.scene_id)
            assert stored is not None
        elif stored["revision"] != base["revision"]:
            return False
        undo = board_store.load_undo(tx, job.scene_id)
        if undo is None or undo["message_id"] != job.message_id:
            # Continuar a mesma resposta mantém o estado de antes dela (o que regenerar restaura).
            board_store.save_undo(tx, job.scene_id, job.message_id, board_store.snapshot(stored), now=now)
        board_store.write_board(tx, job.scene_id, {**new, "message_id": job.message_id}, now=now)
    return True


async def _update(
    provider: NarratorProvider, journey: OpenJourney, job: _Job, previous: asyncio.Task[Any] | None
) -> bool:
    """Roda o extrator e grava. Nunca levanta (exceto cancelamento): falhas vão para o log."""
    # Import tardio: narrative.fill → services.journey_creation → services (session → narration → aqui).
    from henduran.narrative import board as board_engine
    from henduran.services.fill import FillTimeout, run_fill

    if previous is not None:
        await asyncio.wait({previous})  # uma atualização por Cena por vez (sem cancelar a anterior)
    try:
        inputs = await asyncio.to_thread(_read_inputs, journey, job)
        if inputs is None:
            return False
        plan = board_engine.prepare(
            board=inputs.board,
            player_text=inputs.player_text,
            reply_text=job.content,
            player_name=inputs.player_name,
            participants=inputs.participants,
        )
        new = await run_fill(provider, plan, asyncio.Event(), timeout=BOARD_TIMEOUT_S)
        if new is None:
            return False
        applied = await asyncio.to_thread(_apply, journey, job, inputs.board, new)
        if not applied:
            log.info("atualização do Quadro da Cena %s descartada (o estado mudou)", job.scene_id)
        return applied
    except engine.ProposalRejected as exc:
        log.warning("Quadro da Cena %s mantido: propostas recusadas %s", job.scene_id, exc.reasons)
    except FillTimeout:
        log.warning("Quadro da Cena %s mantido: o extrator demorou demais", job.scene_id)
    except ProviderUnavailable as exc:
        log.warning("Quadro da Cena %s mantido: provedor indisponível (%s)", job.scene_id, exc.code)
    except (StorageError, DatabaseError) as exc:
        log.warning("Quadro da Cena %s mantido: erro ao gravar (%s)", job.scene_id, getattr(exc, "code", exc))
    except Exception:  # noqa: BLE001 — a falha do extrator nunca afeta a resposta
        log.exception("Quadro da Cena %s mantido: falha no extrator", job.scene_id)
    return False


__all__ = [
    "BOARD_EVERY_N_TURNS",
    "BOARD_TIMEOUT_S",
    "BOARD_WAIT_S",
    "board_before",
    "board_view",
    "current_board",
    "due",
    "invalidate",
    "restore_for",
    "schedule",
    "wait_pending",
]
