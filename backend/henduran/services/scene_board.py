"""Atualização do Quadro da Cena em segundo plano (ADR-078, itens 2, 3 e 6; ADR-080, item 4).

Depois de cada resposta **concluída** do Narrador da Cena (abertura da Cena, responder, regenerar
e continuar; ``services/narration.py``), :func:`schedule` cria uma tarefa que pede ao extrator
(:mod:`henduran.narrative.board`, executado por :func:`henduran.services.fill.run_fill`) as
mudanças do Quadro e os registros da Cena (NPCs improvisados, memórias dos NPCs e o "O que sei"
da personagem), e o motor valida e grava tudo numa transação. A resposta do Narrador nunca espera
nem depende disso:

- **Falha do extrator** (provedor indisponível, tempo esgotado, propostas recusadas depois de no
  máximo uma nova tentativa, :data:`BOARD_RETRIES`, ADR-080, item 4; erro de banco): o Quadro
  anterior fica, e o motivo vai para o log.
- **NPCs improvisados** ficam com a ficha da reserva por tabela durante a Cena; o Criador de NPCs só
  a escreve na troca de Cena (ADR-080, item 4: durante a Cena, por turno, só o extrator roda além do
  Narrador).
- **Uma atualização por Cena por vez**: a tarefa nova espera a anterior da mesma Cena terminar.
- **Próxima mensagem do jogador** (ADR-080, decisão complementar, que substitui a espera de até 5 s
  da fatia 1): :func:`preempt` **cancela** a atualização pendente, sem gravar nada dela. A resposta
  que ficou sem atualização não se perde: o extrator sempre lê **tudo o que veio depois da última
  atualização gravada** (o Quadro guarda a resposta que o atualizou), então a próxima atualização a
  cobre. Se a próxima resposta não chegar a ser concluída, :func:`catch_up` refaz a atualização
  sobre a última resposta concluída.
- **Atualização velha**: antes de gravar, o motor confere que a Jornada continua aberta, a Cena
  continua aberta, a mensagem continua ``concluida`` com o mesmo texto e na mesma versão
  (:func:`invalidate`, ao regenerar), o Quadro não mudou desde a leitura (``revision``) e a tarefa
  não foi cancelada. Se algo mudou, a atualização é descartada.
- **Desfazer**: a primeira atualização feita por uma resposta guarda o estado anterior em
  ``scene_board_undo``; ao regenerar essa resposta, :func:`restore_for` volta a ele, apaga as
  memórias, os fatos e os NPCs improvisados que ela registrou, e o extrator roda de novo sobre a
  resposta nova.

- **Nome descoberto** (rodada 3): quando o extrator aponta que a resposta mostrou o nome de um NPC
  que a personagem só conhecia pelo identificador, o motor grava a descoberta (``npc_discoveries``,
  bloco ``nome``), um registro no "O que sei" ligado ao NPC e a entrada "Nome" no Log, todos com a
  resposta de origem (regenerar desfaz). Nenhuma chamada extra: é a mesma do extrator.

:data:`BOARD_EVERY_N_TURNS` permite atualizar a cada N respostas (hoje, a cada uma). Cada chamada do
extrator vai para o log com tempo, tentativas e tokens (:func:`henduran.services.fill.log_metrics`).
"""

from __future__ import annotations

import asyncio
import logging
import threading
from dataclasses import dataclass, field
from typing import Any

from henduran.db.connection import DatabaseError, utc_now_iso
from henduran.narrative import scene as engine
from henduran.narrative.periods import PERIOD_LABELS
from henduran.providers.base import NarratorProvider, ProviderUnavailable
from henduran.storage import events as event_store
from henduran.storage import npcs as npc_store
from henduran.storage import places as place_store
from henduran.storage import scene_board as board_store
from henduran.storage import scenes as store
from henduran.storage.errors import StorageError
from henduran.storage.journeys import OpenJourney

log = logging.getLogger("henduran.services.scene_board")

BOARD_EVERY_N_TURNS = 1  # atualiza o Quadro a cada N respostas concluídas do Narrador da Cena
BOARD_TIMEOUT_S = 120.0  # tempo limite do extrator (todas as tentativas)
BOARD_RETRIES = 1  # agente de segundo plano: no máximo uma nova tentativa (ADR-080, item 4)
SPAN_MESSAGES_MAX = 6  # mensagens desde a última atualização lidas pelo extrator (as últimas)
PROFILE_FULL = "completo"
PROFILE_LIGHT = "leve"

# Última atualização agendada por (Jornada, Cena); tarefas vivas (referência forte); versão das mensagens.
_latest: dict[tuple[str, int], tuple[_Job, asyncio.Task[Any]]] = {}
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
    from henduran.narrative.cast import participant_labels

    return board_store.initial_board(
        scene_id=int(scene["id"]),
        player_name=board_store.player_name(journey.db),
        participants=participant_labels(scene.get("participants")),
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
    """``{scene_id, board}`` da Cena aberta (``None`` e ``None`` Fora de Cena). Os NPCs cujo nome a
    personagem ainda não sabe aparecem pelo identificador, também nos textos do Quadro (rodada 3)."""
    from henduran.services.npcs import Masker

    scene = store.open_scene(journey.db)
    public = board_store.public_board(current_board(journey, scene))
    if public is not None:
        masker = Masker.load(journey.db)
        for key in ("place", "moment", "weather"):
            public[key] = masker.text(public[key])
        public["present"] = [
            p if p["is_player"] else {**p, "name": masker.label(p["name"]),
                                      **{f: masker.text(p[f]) for f in board_store.STATE_FIELDS}}
            for p in public["present"]
        ]
        public["threads"] = [{**t, "text": masker.text(t["text"])} for t in public["threads"]]
    return {"scene_id": None if scene is None else scene["id"], "board": public}


# ------------------------------------------------------------------ versões e desfazer
def invalidate(journey: OpenJourney, message_id: int) -> None:
    """A mensagem mudou de texto (regenerar): atualizações pendentes sobre ela são descartadas."""
    key = (journey.id, message_id)
    _versions[key] = _versions.get(key, 0) + 1


def restore_for(journey: OpenJourney, scene_id: int, message_id: int) -> bool:
    """A resposta ``message_id`` foi trocada: apaga o que ela registrou (memórias, fatos e NPCs
    improvisados) e volta o Quadro ao estado anterior a ela, se ela foi a última a atualizá-lo."""
    with journey.db.transaction() as tx:
        undone = npc_store.undo_message(tx, message_id)
        undone["log"] = event_store.delete_names_found(tx, message_id)
        if any(undone.values()):
            log.info("registros da resposta %s desfeitos: %s", message_id, undone)
        board = board_store.load_board(tx, scene_id)
        undo = board_store.load_undo(tx, scene_id)
        if board is None or undo is None or undo["message_id"] != message_id or board["message_id"] != message_id:
            return False
        board_store.write_board(tx, scene_id, undo["data"], now=utc_now_iso())
    return True


# ------------------------------------------------------------------ agendamento
@dataclass
class _Job:
    scene_id: int
    message_id: int
    content: str
    version: int
    profile: str = PROFILE_FULL
    stop: threading.Event = field(default_factory=threading.Event)  # cancelada: nada mais é gravado
    applying: asyncio.Future[Any] | None = None  # a gravação em curso (numa thread)


def _key(journey: OpenJourney, scene_id: int) -> tuple[str, int]:
    return (journey.id, scene_id)


def _alive(task: asyncio.Task[Any]) -> bool:
    if task.done():
        return False
    try:
        return task.get_loop() is asyncio.get_running_loop()
    except RuntimeError:
        return False


def _pending_entry(journey: OpenJourney, scene_id: int) -> tuple[_Job, asyncio.Task[Any]] | None:
    entry = _latest.get(_key(journey, scene_id))
    if entry is None or not _alive(entry[1]):
        return None
    return entry


def _pending(journey: OpenJourney, scene_id: int) -> asyncio.Task[Any] | None:
    entry = _pending_entry(journey, scene_id)
    return None if entry is None else entry[1]


def pending_tasks(journey: OpenJourney) -> list[asyncio.Task[Any]]:
    """As atualizações pendentes de qualquer Cena da Jornada (os outros agentes esperam por elas)."""
    return [task for (jid, _), (_, task) in list(_latest.items()) if jid == journey.id and _alive(task)]


async def wait_pending(journey: OpenJourney, scene_id: int | None, timeout: float) -> bool:
    """Espera a atualização pendente do Quadro da Cena até ``timeout`` s (para testes e ferramentas;
    a resposta do Narrador não espera: :func:`preempt`). ``True`` se não ficou nada pendente."""
    if scene_id is None:
        return True
    task = _pending(journey, scene_id)
    if task is None:
        return True
    done, _ = await asyncio.wait({task}, timeout=timeout)
    return bool(done)


async def preempt(journey: OpenJourney, scene_id: int | None) -> bool:
    """O jogador mandou a próxima mensagem: cancela a atualização pendente do Quadro (ADR-080).

    Nada da tarefa cancelada é gravado (uma gravação já começada termina antes; ela é atômica).
    ``True`` se havia uma atualização pendente.
    """
    if scene_id is None:
        return False
    entry = _pending_entry(journey, scene_id)
    if entry is None:
        return False
    job, task = entry
    job.stop.set()
    task.cancel()
    await asyncio.wait({task})
    if job.applying is not None:
        await asyncio.wait({job.applying})
    log.info("atualização do Quadro da Cena %s cancelada pela próxima mensagem; será refeita depois", scene_id)
    return True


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
    provider: NarratorProvider,
    journey: OpenJourney,
    scene_id: int,
    message: dict[str, Any] | None,
    *,
    profile: str = PROFILE_FULL,
    on_done: Any = None,
) -> asyncio.Task[Any] | None:
    """Agenda a atualização do Quadro pela resposta ``message`` (só ``concluida``, no canal da Cena).

    ``profile``: o perfil dos agentes (``completo`` ou ``leve``); no leve, os NPCs improvisados
    ficam só com a ficha da reserva por tabela. ``on_done``: chamado (sem argumentos) quando a
    atualização termina sem ser cancelada (o Criador de NPCs continua dali).
    """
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
        profile=profile,
    )
    previous = _pending(journey, scene_id)
    task = asyncio.get_running_loop().create_task(_update(provider, journey, job, previous))
    key = _key(journey, scene_id)
    _latest[key] = (job, task)
    _running.add(task)

    def finished(t: asyncio.Task[Any]) -> None:
        _running.discard(t)
        entry = _latest.get(key)
        if entry is not None and entry[1] is t:
            del _latest[key]
        if t.cancelled():
            return
        if t.exception() is not None:  # _update já registra; só não deixa sem leitura
            log.error("atualização do Quadro terminou com erro: %r", t.exception())
        if on_done is not None:
            try:
                on_done()
            except Exception:  # noqa: BLE001
                log.exception("falha ao continuar depois da atualização do Quadro")

    task.add_done_callback(finished)
    return task


def _last_done_reply(journey: OpenJourney, scene_id: int) -> dict[str, Any] | None:
    if journey.closed:
        return None
    with journey.db.transaction() as tx:
        scene = store.get_scene(tx, scene_id)
        if scene is None or scene.get("status") != "aberta":
            return None
        row = tx.query_one(
            "SELECT id FROM messages WHERE channel = 'cena' AND scene_id = ? AND role = 'narrador' "
            "AND status = 'concluida' ORDER BY id DESC LIMIT 1",
            (scene_id,),
        )
        if row is None:
            return None
        board = board_store.load_board(tx, scene_id)
        if board is not None and board.get("message_id") is not None and int(board["message_id"]) >= int(row[0]):
            return None  # o Quadro já cobre a última resposta
        return store.get_message(tx, int(row[0]))


def catch_up(
    provider: NarratorProvider, journey: OpenJourney, scene_id: int | None, *, profile: str = PROFILE_FULL,
    on_done: Any = None,
) -> asyncio.Task[Any] | None:
    """Refaz a atualização cancelada sobre a última resposta concluída, se o Quadro ainda não a cobre
    (a resposta seguinte foi cancelada ou falhou). Cria uma tarefa e volta na hora."""
    if scene_id is None:
        return None

    async def run() -> None:
        try:
            message = await asyncio.to_thread(_last_done_reply, journey, scene_id)
        except (StorageError, DatabaseError) as exc:
            log.warning("Quadro da Cena %s: não foi possível refazer a atualização (%s)", scene_id, exc)
            return
        if message is not None:
            schedule(provider, journey, scene_id, message, profile=profile, on_done=on_done)
        elif on_done is not None:
            on_done()

    task = asyncio.get_running_loop().create_task(run())
    _running.add(task)
    task.add_done_callback(_running.discard)
    return task


@dataclass(frozen=True)
class _Inputs:
    board: dict[str, Any]
    player_text: str | None
    reply_text: str
    player_name: str | None
    participants: list[str]
    npc_names: list[str]
    place_id: str | None
    aliases: dict[str, str] = field(default_factory=dict)  # identificador → nome
    unknown_names: dict[str, str] = field(default_factory=dict)  # nome → identificador (nome não descoberto)


def _read_inputs(journey: OpenJourney, job: _Job) -> _Inputs | None:
    """Lê o que o extrator precisa. Dentro de uma transação: fechar a Jornada espera o fim da leitura
    (uma leitura em segundo plano não pode correr junto com ``Database.close``)."""
    if journey.closed or job.stop.is_set():
        return None
    with journey.db.transaction():
        return _read_inputs_locked(journey, job)


def _span(journey: OpenJourney, job: _Job, board: dict[str, Any]) -> tuple[str | None, str]:
    """As mensagens da Cena desde a última atualização gravada até ``job`` (a que ficou sem
    atualização por cancelamento entra aqui): ``(texto do jogador, texto do Narrador)``.

    Continuar a resposta que já atualizou o Quadro relê só ela (e a mensagem do jogador antes dela).
    """
    base = board.get("message_id")
    if base is not None and int(base) == job.message_id:
        row = journey.db.query_one(
            "SELECT id FROM messages WHERE channel = 'cena' AND scene_id = ? AND role = 'jogador' "
            "AND status = 'concluida' AND id < ? ORDER BY id DESC LIMIT 1",
            (job.scene_id, job.message_id),
        )
        base = None if row is None else int(row[0]) - 1
        if base is None:
            base = job.message_id - 1
    rows = journey.db.query_all(
        "SELECT id, role, content FROM messages WHERE channel = 'cena' AND scene_id = ? AND status = 'concluida' "
        "AND id > ? AND id <= ? ORDER BY id",
        (job.scene_id, -1 if base is None else int(base), job.message_id),
    )
    rows = rows[-SPAN_MESSAGES_MAX:]
    player = [r["content"] for r in rows if r["role"] == store.ROLE_PLAYER]
    narrator = [job.content if r["id"] == job.message_id else r["content"] for r in rows
                if r["role"] == store.ROLE_NARRATOR]
    return ("\n\n".join(player) or None), ("\n\n".join(narrator) or job.content)


def _read_inputs_locked(journey: OpenJourney, job: _Job) -> _Inputs | None:
    if not _fresh(journey, job):
        return None
    scene = store.get_scene(journey.db, job.scene_id)
    if scene is None or scene.get("status") != "aberta":
        return None
    from henduran.narrative.cast import participant_labels

    board = current_board(journey, scene)
    assert board is not None
    player_text, reply_text = _span(journey, job, board)
    npcs = npc_store.list_npcs(journey.db)
    known = npc_store.names_found(journey.db)
    return _Inputs(
        board=board,
        player_text=player_text,
        reply_text=reply_text,
        player_name=board_store.player_name(journey.db),
        participants=participant_labels(scene.get("participants")),
        npc_names=[n["name"] for n in npcs],
        place_id=scene.get("place_id"),
        aliases={n["alias"]: n["name"] for n in npcs if n["alias"]},
        unknown_names={n["name"]: n["alias"] for n in npcs if not n["unnamed"] and int(n["id"]) not in known},
    )


def _fresh(journey: OpenJourney, job: _Job, db: Any = None) -> bool:
    if job.stop.is_set() or _versions.get((journey.id, job.message_id), 0) != job.version:
        return False
    message = store.get_message(db or journey.db, job.message_id)
    return (
        message is not None
        and message["status"] == store.STATUS_DONE
        and message["scene_id"] == job.scene_id
        and message["content"] == job.content
    )


def _apply_records(
    tx: Any, journey: OpenJourney, job: _Job, records: dict[str, list[dict[str, str]]], place_id: str | None,
    present: list[dict[str, Any]], player_name: str | None, now: str,
) -> None:
    """Grava os registros validados: NPCs improvisados (com o sorteio), memórias, fatos (com as pessoas
    ligadas, só NPCs registrados), descobertas e nomes descobertos; e o "visto por último" de quem está presente."""
    from henduran.narrative import cast as cast_engine

    used = {n["name_key"] for n in npc_store.list_npcs(tx)}
    if player_name:
        used.add(cast_engine.name_key(player_name))
    for item in records.get("new_npcs", []):
        if npc_store.find_by_name(tx, item["name"]) is not None:
            continue
        rng = cast_engine.scene_rng(journey.id, job.scene_id, cast_engine.name_key(item["name"]))
        ingredients = cast_engine.draw_npc(rng, used_names=used, place_type=None, name=item["name"],
                                           role=item["role"], gender=item.get("gender") or None)
        npc_store.insert_npc(  # apresentado pelo nome na resposta: o nome já é conhecido
            tx, ingredients, origin=npc_store.ORIGIN_IMPROVISED, home_place_id=place_id, scene_id=job.scene_id,
            message_id=job.message_id, pending=job.profile != PROFILE_LIGHT, now=now, name_known=True,
        )
    for item in records.get("npc_memories", []):
        npc = npc_store.find_by_name(tx, item["npc"])
        if npc is not None:
            npc_store.add_memory(tx, int(npc["id"]), item["text"], item["confidence"],
                                 source=npc_store.MEMORY_BY_EXTRACTOR, scene_id=job.scene_id,
                                 message_id=job.message_id, now=now)
    for item in records.get("knowledge", []):
        people = [npc_store.find_by_name(tx, name) for name in item.get("people", [])]
        npc_store.add_knowledge(tx, item["subject"], item["text"], item["origin"], scene_id=job.scene_id,
                                message_id=job.message_id, now=now, npc_ids=[int(n["id"]) for n in people if n])
    for item in records.get("discoveries", []):
        npc = npc_store.find_by_name(tx, item["name"])
        if npc is not None:  # já descoberto: add_discovery não muda nada
            npc_store.add_discovery(tx, int(npc["id"]), item["block"], scene_id=job.scene_id,
                                    message_id=job.message_id, now=now)
    for item in records.get("names_found", []):
        _name_found(tx, job, item, now)
    for person in present:
        npc = None if person.get("is_player") else npc_store.find_by_name(tx, person["name"])
        if npc is not None:
            npc_store.touch_seen(tx, int(npc["id"]), job.scene_id, now)


# Origem do registro "O que sei" da descoberta do nome, pelo jeito como a personagem o soube.
NAME_ORIGINS = {"se apresentou": "viu", "alguém disse": "ouviu dizer", "leu": "viu"}


def _name_found(tx: Any, job: _Job, item: dict[str, str], now: str) -> None:
    """Grava a descoberta do nome (se ainda não houver): a descoberta, o registro no "O que sei" ligado
    ao NPC e a entrada "Nome" no Log, todos com a resposta de origem (regenerar desfaz)."""
    from henduran.narrative import cast as cast_engine

    npc = npc_store.find_by_name(tx, item["npc"])
    if npc is None or npc["unnamed"]:
        return
    if not npc_store.add_name_found(tx, int(npc["id"]), source=npc_store.NAME_BY_EXTRACTOR, how=item["how"],
                                    scene_id=job.scene_id, message_id=job.message_id, now=now):
        return  # já conhecido
    article = cast_engine.article(npc["gender"])
    npc_store.add_knowledge(tx, npc["name"], f"O nome d{article} {npc['alias']} é {npc['name']}.",
                            NAME_ORIGINS.get(item["how"], "viu"), scene_id=job.scene_id, message_id=job.message_id,
                            now=now, npc_ids=[int(npc["id"])])
    event_store.insert_event(tx, event_store.NAME_FOUND, scene_id=job.scene_id, now=now, data={
        "npc_id": int(npc["id"]), "name": npc["name"], "alias": npc["alias"], "article": article,
        "how": item["how"], "message_id": job.message_id,
    })


def _apply(journey: OpenJourney, job: _Job, inputs: _Inputs, new: dict[str, Any]) -> bool:
    """Grava o Quadro novo e os registros se nada mudou desde a leitura. ``False`` se a atualização ficou velha."""
    base = inputs.board
    if journey.closed or job.stop.is_set():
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
        _apply_records(tx, journey, job, new.get("records") or {}, inputs.place_id, new["present"],
                       inputs.player_name, now)
    return True


async def _update(
    provider: NarratorProvider, journey: OpenJourney, job: _Job, previous: asyncio.Task[Any] | None
) -> bool:
    """Roda o extrator e grava. Nunca levanta (exceto cancelamento): falhas vão para o log."""
    # Import tardio: narrative.fill → services.journey_creation → services (session → narration → aqui).
    from henduran.narrative import board as board_engine
    from henduran.services.fill import FillTimeout, log_metrics, new_metrics, run_fill

    if previous is not None:
        await asyncio.wait({previous})  # uma atualização por Cena por vez (sem cancelar a anterior)
    metrics = new_metrics()
    outcome = "falhou"
    try:
        inputs = await asyncio.to_thread(_read_inputs, journey, job)
        if inputs is None:
            return False
        plan = board_engine.prepare(
            board=inputs.board,
            player_text=inputs.player_text,
            reply_text=inputs.reply_text,
            player_name=inputs.player_name,
            participants=inputs.participants,
            npc_names=inputs.npc_names,
            aliases=inputs.aliases,
            unknown_names=inputs.unknown_names,
        )
        new = await run_fill(provider, plan, asyncio.Event(), timeout=BOARD_TIMEOUT_S, retries=BOARD_RETRIES,
                             metrics=metrics)
        if new is None:
            return False
        job.applying = asyncio.ensure_future(asyncio.to_thread(_apply, journey, job, inputs, new))
        applied = await asyncio.shield(job.applying)
        outcome = "gravado" if applied else "descartado"
        if not applied:
            log.info("atualização do Quadro da Cena %s descartada (o estado mudou)", job.scene_id)
        return applied
    except asyncio.CancelledError:
        outcome = "cancelado"
        raise
    except engine.ProposalRejected as exc:
        # Os motivos citam nomes (inclusive os que a personagem ainda não sabe): só a contagem vai para o log.
        log.warning("Quadro da Cena %s mantido: %d proposta(s) recusada(s)", job.scene_id, len(exc.reasons))
    except FillTimeout:
        log.warning("Quadro da Cena %s mantido: o extrator demorou demais", job.scene_id)
    except ProviderUnavailable as exc:
        log.warning("Quadro da Cena %s mantido: provedor indisponível (%s)", job.scene_id, exc.code)
    except (StorageError, DatabaseError) as exc:
        log.warning("Quadro da Cena %s mantido: erro ao gravar (%s)", job.scene_id, getattr(exc, "code", exc))
    except Exception:  # noqa: BLE001 — a falha do extrator nunca afeta a resposta
        log.exception("Quadro da Cena %s mantido: falha no extrator", job.scene_id)
    finally:
        if metrics["attempts"]:
            log_metrics("extrator do Quadro", metrics, outcome)
    return False


__all__ = [
    "BOARD_EVERY_N_TURNS",
    "BOARD_RETRIES",
    "BOARD_TIMEOUT_S",
    "PROFILE_FULL",
    "PROFILE_LIGHT",
    "board_before",
    "board_view",
    "catch_up",
    "current_board",
    "due",
    "invalidate",
    "pending_tasks",
    "preempt",
    "restore_for",
    "schedule",
    "wait_pending",
]
