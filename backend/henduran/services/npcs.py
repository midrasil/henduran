"""NPCs da Jornada: elenco da Cena, agente Criador de NPCs em segundo plano e Diário (ADR-078, item 6; ADR-080).

**Elenco** (``docs/main/design/elenco-da-cena.md``): ao preparar a Cena (Cena inicial e aceite da
proposta do Aduran), :func:`plan_cast` monta o elenco por código (:func:`henduran.narrative.cast.plan_cast`)
antes da narração, para o Narrador já recebê-lo na abertura; :func:`cast_writer` devolve a função que
a transação que abre a Cena chama para gravar os NPCs novos (ligados ao lugar da Cena), atualizar o
"visto por último" de quem voltou e pôr todos no Quadro inicial.

**Criador de NPCs** (:mod:`henduran.narrative.npc_maker`): :func:`resume` cria (se ainda não houver)
uma tarefa por Jornada que escreve, um por vez, as fichas pendentes (``sheet_pending``). Só é chamado
na **troca de Cena** (abertura ou aceite, encerramento; ADR-080, item 4): durante a Cena, o extrator é
o único agente do turno, e os improvisados ficam com a ficha por tabela até a troca. Ela espera
as atualizações do Quadro da Jornada terminarem (o extrator vem antes), nunca segura a
resposta do Narrador e tem no máximo uma nova tentativa; falha → fica a ficha da reserva por tabela,
sem erro para o jogador. :func:`preempt` a cancela quando o jogador manda a próxima mensagem (nada
da tarefa cancelada é gravado; a ficha continua pendente e é refeita depois). No perfil ``leve``, os
NPCs já nascem sem ficha pendente (só a reserva por tabela).

**Diário** (``09-tela-da-jornada.md``, item 2.9): leitura da lista e da ficha, "O que sei" por
assunto, correção da ficha pelo jogador (marca o campo como corrigido; o Criador e o extrator nunca
o sobrescrevem), revelar ou esconder o segredo e anotações.

**Nome desconhecido** (rodada 3): enquanto a personagem não descobriu o nome de um NPC
(``npc_store.name_found``), **nenhuma** leitura devolve o nome: os cartões e a ficha trazem ``name``
nulo e o identificador (``alias``, com o ``article`` derivado do gênero); a presença no Quadro, as
pessoas do "O que sei" e o Quadro da Cena (:func:`henduran.services.scene_board.board_view`) usam o
identificador; e os textos escritos pelos agentes (ficha, memórias, "O que sei", estados do Quadro)
passam por :class:`Masker`, que troca o nome pelo identificador. O nome não pode ser espiado. As
mensagens do chat (texto do Narrador) não são alteradas. Os logs dos agentes citam o NPC pelo id.

**Marca "novo"**: :func:`open_diary` registra a abertura do Diário; os registros, os NPCs e as
descobertas de nome posteriores à abertura anterior vêm com ``new``/``name_new``.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import re
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from henduran.db.connection import DatabaseError, utc_now_iso
from henduran.narrative import cast as cast_engine
from henduran.narrative import scene as engine
from henduran.providers.base import NarratorProvider, ProviderUnavailable
from henduran.services import scene_board as board_service
from henduran.storage import npcs as npc_store
from henduran.storage import places as place_store
from henduran.storage import scene_board as board_store
from henduran.storage import scenes as store
from henduran.storage.errors import StorageError
from henduran.storage.journeys import OpenJourney

log = logging.getLogger("henduran.services.npcs")

PROFILES = (board_service.PROFILE_FULL, board_service.PROFILE_LIGHT)
MAKER_TIMEOUT_S = 120.0  # tempo limite do Criador por NPC (todas as tentativas)
FILTERS = ("todos", "nesta_cena", "fora_da_cena")


class DiaryInvalid(Exception):
    """Pedido do Diário inválido (422); ``errors`` traz os erros por campo."""

    def __init__(self, code: str, message: str, errors: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.errors = errors or []


def check_profile(profile: Any) -> str:
    return profile if profile in PROFILES else board_service.PROFILE_FULL


# ------------------------------------------------------------------ elenco
@dataclass(frozen=True)
class CastPlan:
    members: list[cast_engine.CastMember]
    sheets: list[dict[str, Any]]  # as fichas que a abertura recebe (os existentes, do banco; os novos, do sorteio)
    profile: str = board_service.PROFILE_FULL
    leftovers: list[str] = field(default_factory=list)  # participantes fora do elenco (texto), para o Quadro

    @property
    def names(self) -> list[str]:
        return [m.name for m in self.members]


def _next_scene_id(db: Any) -> int:
    row = db.query_one("SELECT seq FROM sqlite_sequence WHERE name = 'scenes'")
    top = db.query_one("SELECT COALESCE(MAX(id), 0) FROM scenes")[0]
    return max(int(row[0]) if row is not None else 0, int(top)) + 1


def ingredients_sheet(
    ingredients: cast_engine.Ingredients, *, alias: str = "", descriptor: str = "", name_known: bool = True
) -> dict[str, Any]:
    """A ficha de um NPC ainda não gravado (só o sorteio e a reserva por tabela), no formato do banco."""
    return {
        "id": None, "name": ingredients.name, "alias": alias, "descriptor": descriptor, "name_known": name_known,
        "role": ingredients.role, "gender": ingredients.gender,
        "age": ingredients.age, "traits": list(ingredients.traits), "attitude": ingredients.attitude,
        "home_place_id": None, **{f: "" for f in npc_store.SHEET_FIELDS},
        "wants": ingredients.wants, "fears": ingredients.fears, "mannerisms": ingredients.mannerism,
        "memories": [],
        "unknown_blocks": list(npc_store.BLOCK_NAMES),  # NPC novo: a personagem ainda não conhece nada dele
    }


def plan_cast(
    journey: OpenJourney,
    *,
    participants: Iterable[str],
    place_id: str | None,
    place_type: str | None,
    profile: str = board_service.PROFILE_FULL,
) -> CastPlan:
    """O elenco da Cena que vai abrir (não grava nada). Semente: a da Jornada + o id que a Cena vai ter."""
    db = journey.db
    npcs = npc_store.list_npcs(db)
    rng = cast_engine.scene_rng(journey.id, _next_scene_id(db))
    participants = list(participants)
    player = board_store.player_name(db)
    members = cast_engine.plan_cast(
        rng,
        participants=participants,
        npcs=npcs,
        place_id=place_id,
        place_type=place_type,
        player_name=player,
    )
    by_id = {int(n["id"]): n for n in npcs}
    sheets = []
    for m in members:
        if m.npc_id is not None:
            sheets.append(with_memories(db, by_id[m.npc_id]))
        else:
            assert m.new is not None
            sheets.append(ingredients_sheet(m.new, alias=m.alias, descriptor=m.descriptor, name_known=m.name_known))
    return CastPlan(members=members, sheets=sheets, profile=check_profile(profile),
                    leftovers=cast_engine.uncast_labels(members, participants, player))


def cast_writer(plan: CastPlan | None) -> Callable[[Any, int, str, str], list[str]] | None:
    """A gravação do elenco, chamada dentro da transação que abre a Cena: ``(tx, scene_id, place_id, now)``
    → os nomes que entram no Quadro inicial."""
    if plan is None:
        return None

    def write(tx: Any, scene_id: int, place_id: str, now: str) -> list[str]:
        names = []
        pending = plan.profile != board_service.PROFILE_LIGHT
        for m in plan.members:
            if m.npc_id is not None:
                if npc_store.get_npc(tx, m.npc_id) is None:
                    continue
                npc_store.touch_seen(tx, m.npc_id, scene_id, now)
            else:
                assert m.new is not None
                if npc_store.find_by_name(tx, m.name) is not None:  # improvável: a Jornada é exclusiva
                    continue
                npc_store.insert_npc(tx, m.new, origin=npc_store.ORIGIN_CAST, home_place_id=place_id,
                                     scene_id=scene_id, message_id=None, pending=pending, now=now,
                                     alias=m.alias, descriptor=m.descriptor, name_known=m.name_known)
            names.append(m.name)
        return names + list(plan.leftovers)

    return write


# ------------------------------------------------------------------ fichas para os prompts
MEMORIES_IN_PROMPT = 3


def name_known(db: Any, npc: dict[str, Any]) -> bool:
    """Se a personagem sabe o nome do NPC: só pela descoberta registrada (NPC antigo sem nome real: não)."""
    return not npc.get("unnamed") and npc_store.name_found(db, int(npc["id"])) is not None


def with_memories(db: Any, npc: dict[str, Any], limit: int = MEMORIES_IN_PROMPT) -> dict[str, Any]:
    """A ficha para o prompt: com as últimas memórias, os blocos que a personagem ainda não conhece
    (``unknown_blocks``; o Narrador da Cena não deve tratá-los como sabidos) e se ela sabe o nome
    (``name_known``)."""
    found = npc_store.discoveries(db, int(npc["id"]))
    return {
        **npc,
        "name_known": name_known(db, npc),
        "memories": npc_store.memories(db, int(npc["id"]), limit=limit),
        "unknown_blocks": [b for b in npc_store.BLOCK_NAMES if b not in found],
    }


def present_sheets(journey: OpenJourney, board: dict[str, Any] | None, limit: int = 4) -> list[dict[str, Any]]:
    """As fichas dos NPCs registrados presentes no Quadro, na ordem do Quadro (no máximo ``limit``)."""
    if not board:
        return []
    names = [p["name"] for p in board.get("present") or [] if not p.get("is_player")]
    return [with_memories(journey.db, n) for n in npc_store.by_names(journey.db, names)[:limit]]


def roster(journey: OpenJourney) -> list[dict[str, Any]]:
    """Todos os NPCs, do visto mais recentemente ao mais antigo (para a lista curta do Aduran), com ``name_known``."""
    known = npc_store.names_found(journey.db)
    return [{**n, "name_known": not n["unnamed"] and int(n["id"]) in known} for n in npc_store.list_npcs(journey.db)]


def mentioned_sheets(journey: OpenJourney, texts: Iterable[str], limit: int = 4) -> list[dict[str, Any]]:
    """As fichas completas dos NPCs cujo nome ou identificador aparece em ``texts`` (para o Aduran)."""
    joined = cast_engine.name_key(" ".join(t for t in texts if t))
    found = []
    for npc in npc_store.list_npcs(journey.db):
        keys = [k for k in (npc["name_key"], npc.get("alias") or "") if k]
        if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", joined) for k in keys):
            found.append({**with_memories(journey.db, npc), "unknown_blocks": []})  # o Aduran sabe tudo
            if len(found) >= limit:
                break
    return found


def hide_unknown_names(journey: OpenJourney, proposal: Any) -> Any:
    """A proposta de Cena do Aduran sem os nomes que a personagem ainda não sabe: o participante com o
    nome de um NPC assim vira o identificador dele, e o título e o motivo passam por :class:`Masker`
    (o Aduran conhece os nomes; a proposta é mostrada ao jogador)."""
    masker = Masker.load(journey.db)
    if not masker.masked:
        return proposal
    people = []
    for p in cast_engine.participants_of(proposal.participants):
        npc = masker.masked.get(cast_engine.name_key(p.name)) if p.name else None
        people.append(p if npc is None else cast_engine.Participant(
            alias=npc["alias"], descriptor=p.descriptor or npc.get("descriptor") or ""))
    return dataclasses.replace(proposal, participants=tuple(people), title=masker.text(proposal.title),
                               motive=masker.text(proposal.motive))


# ------------------------------------------------------------------ Criador de NPCs em segundo plano
@dataclass
class _MakerRun:
    profile: str
    stop: threading.Event = field(default_factory=threading.Event)
    applying: asyncio.Future[Any] | None = None


_makers: dict[str, tuple[_MakerRun, asyncio.Task[Any]]] = {}
_maker_tasks: set[asyncio.Task[Any]] = set()


def _maker_alive(journey: OpenJourney) -> tuple[_MakerRun, asyncio.Task[Any]] | None:
    entry = _makers.get(journey.id)
    if entry is None or entry[1].done():
        return None
    try:
        if entry[1].get_loop() is not asyncio.get_running_loop():
            return None
    except RuntimeError:
        return None
    return entry


def resume(provider: NarratorProvider, journey: OpenJourney, profile: str = board_service.PROFILE_FULL) -> None:
    """Põe o Criador para escrever as fichas pendentes (se ainda não estiver). Volta na hora."""
    if check_profile(profile) == board_service.PROFILE_LIGHT or journey.closed:
        return
    if _maker_alive(journey) is not None:
        return
    run = _MakerRun(profile=profile)
    task = asyncio.get_running_loop().create_task(_make_sheets(provider, journey, run))
    _makers[journey.id] = (run, task)
    _maker_tasks.add(task)

    def finished(t: asyncio.Task[Any]) -> None:
        _maker_tasks.discard(t)
        entry = _makers.get(journey.id)
        if entry is not None and entry[1] is t:
            del _makers[journey.id]
        if not t.cancelled() and t.exception() is not None:
            log.error("Criador de NPCs terminou com erro: %r", t.exception())

    task.add_done_callback(finished)


async def preempt(journey: OpenJourney) -> bool:
    """O jogador mandou a próxima mensagem: cancela o Criador (a ficha em curso continua pendente)."""
    entry = _maker_alive(journey)
    if entry is None:
        return False
    run, task = entry
    run.stop.set()
    task.cancel()
    await asyncio.wait({task})
    if run.applying is not None:
        await asyncio.wait({run.applying})
    log.info("Criador de NPCs cancelado pela próxima mensagem; as fichas pendentes ficam para depois")
    return True


async def wait_idle(journey: OpenJourney, timeout: float) -> bool:
    """Espera o Criador terminar (para testes e ferramentas). ``True`` se não ficou nada em curso."""
    entry = _maker_alive(journey)
    if entry is None:
        return True
    done, _ = await asyncio.wait({entry[1]}, timeout=timeout)
    return bool(done)


@dataclass(frozen=True)
class _MakerInputs:
    npc: dict[str, Any]
    world: Any
    place: dict[str, Any] | None
    motive: str | None


def _next_pending(journey: OpenJourney, skip: set[int]) -> _MakerInputs | None:
    if journey.closed:
        return None
    with journey.db.transaction():
        for npc in npc_store.pending_sheets(journey.db):
            if int(npc["id"]) in skip:
                continue
            world = journey.world_content()
            place = engine.find_place(world, place_store.journey_places(journey.db), npc.get("home_place_id"))
            scene = store.get_scene(journey.db, int(npc["origin_scene_id"])) if npc.get("origin_scene_id") else None
            return _MakerInputs(npc=npc, world=world, place=place, motive=None if scene is None else scene["motive"])
    return None


def _write_sheet(journey: OpenJourney, run: _MakerRun, npc: dict[str, Any], sheet: dict[str, str] | None) -> bool:
    """Grava a ficha do Criador (ou só tira a pendência: ``sheet`` nulo = fica a reserva por tabela)."""
    if journey.closed or run.stop.is_set():
        return False
    with journey.db.transaction() as tx:
        if run.stop.is_set():
            return False
        current = npc_store.get_npc(tx, int(npc["id"]))
        if current is None or current["name_key"] != npc["name_key"] or not current["sheet_pending"]:
            return False
        now = utc_now_iso()
        if sheet is None:
            npc_store.finish_with_table(tx, int(npc["id"]), now)
        else:
            npc_store.apply_sheet(tx, int(npc["id"]), sheet, now)
    return True


async def _make_sheets(provider: NarratorProvider, journey: OpenJourney, run: _MakerRun) -> None:
    """Escreve as fichas pendentes, uma por vez, depois das atualizações do Quadro da Jornada."""
    from henduran.narrative import npc_maker
    from henduran.services.fill import FillTimeout, log_metrics, new_metrics, run_fill

    tried: set[int] = set()
    while not run.stop.is_set():
        busy = board_service.pending_tasks(journey)
        if busy:
            await asyncio.wait(busy)  # o extrator do turno vem antes
            continue
        try:
            inputs = await asyncio.to_thread(_next_pending, journey, tried)
        except (StorageError, DatabaseError) as exc:
            log.warning("Criador de NPCs parado: erro ao ler (%s)", getattr(exc, "code", exc))
            return
        if inputs is None:
            return
        npc = inputs.npc
        tried.add(int(npc["id"]))
        metrics = new_metrics()
        sheet: dict[str, str] | None = None
        outcome = "reserva por tabela"
        try:
            plan = npc_maker.prepare(npc=npc, world=inputs.world, place=inputs.place, motive=inputs.motive)
            sheet = await run_fill(provider, plan, asyncio.Event(), timeout=MAKER_TIMEOUT_S,
                                   retries=npc_maker.RETRIES, metrics=metrics)
            outcome = "gravado"
        except asyncio.CancelledError:
            outcome = "cancelado"
            raise
        except engine.ProposalRejected as exc:  # os motivos podem citar o nome: só a contagem vai para o log
            log.warning("ficha do NPC %s fica a da tabela: %d proposta(s) recusada(s)", npc["id"], len(exc.reasons))
        except FillTimeout:
            log.warning("ficha do NPC %s fica a da tabela: o Criador demorou demais", npc["id"])
        except ProviderUnavailable as exc:
            log.warning("ficha do NPC %s fica a da tabela: provedor indisponível (%s)", npc["id"], exc.code)
        except Exception:  # noqa: BLE001 — a falha do Criador nunca afeta o jogo
            log.exception("ficha do NPC %s fica a da tabela: falha no Criador", npc["id"])
        finally:
            if metrics["attempts"]:
                log_metrics("Criador de NPCs", metrics, outcome)
        try:
            run.applying = asyncio.ensure_future(asyncio.to_thread(_write_sheet, journey, run, npc, sheet))
            await asyncio.shield(run.applying)
        except (StorageError, DatabaseError) as exc:
            log.warning("ficha do NPC %s não gravada (%s)", npc["id"], getattr(exc, "code", exc))


# ------------------------------------------------------------------ Diário: leitura
class Masker:
    """Esconde os nomes que a personagem ainda não sabe: ``label`` troca o nome (do Quadro ou de um
    registro) pelo identificador, e ``text`` troca o nome, como palavra inteira, dentro de um texto escrito
    pelos agentes. NPCs antigos sem nome real (``unnamed``) não têm nome a esconder."""

    def __init__(self, npcs: list[dict[str, Any]], known: dict[int, dict[str, Any]]) -> None:
        self.masked = {n["name_key"]: n for n in npcs if not n["unnamed"] and int(n["id"]) not in known}
        self.unknown = {n["name_key"]: n for n in npcs if n["unnamed"] or int(n["id"]) not in known}
        names = sorted(self.masked.values(), key=lambda n: len(n["name"]), reverse=True)
        self._patterns = [(re.compile(rf"(?<!\w){re.escape(n['name'])}(?!\w)", re.IGNORECASE), n["alias"])
                          for n in names]

    @classmethod
    def load(cls, db: Any) -> Masker:
        return cls(npc_store.list_npcs(db), npc_store.names_found(db))

    def label(self, name: str) -> str:
        """O nome como pode ser mostrado: o identificador, se a personagem não sabe o nome."""
        npc = self.unknown.get(cast_engine.name_key(name))
        return npc["alias"] if npc is not None else name

    def text(self, value: Any) -> Any:
        if not isinstance(value, str) or not value:
            return value
        for pattern, alias in self._patterns:
            value = pattern.sub(alias, value)
        return value


def _present_keys(journey: OpenJourney) -> set[str]:
    scene = store.open_scene(journey.db)
    board = board_service.current_board(journey, scene)
    if not board:
        return set()
    return {cast_engine.name_key(p["name"]) for p in board["present"] if not p.get("is_player")}


def _scene_numbers(db: Any) -> dict[int, int]:
    """id → número da Cena (a ordem, como no título "Cena N" das Cenas sem título)."""
    rows = db.query_all("SELECT id, (SELECT COUNT(*) FROM scenes s2 WHERE s2.id <= scenes.id) AS number FROM scenes")
    return {int(r["id"]): int(r["number"]) for r in rows}


def _is_new(created_at: str | None, since: str | None) -> bool:
    """Entrou depois da abertura anterior do Diário (nunca aberto: tudo é novo)."""
    return created_at is not None and (since is None or created_at > since)


def _discovery_state(db: Any, npc_id: int, numbers: dict[int, int]) -> dict[str, Any]:
    found = npc_store.discoveries(db, npc_id)
    discovered = [
        {"block": b, "scene_id": found[b]["scene_id"], "scene_number": numbers.get(found[b]["scene_id"] or -1),
         "created_at": found[b]["created_at"]}
        for b in npc_store.BLOCK_NAMES if b in found
    ]
    return {"discovered": discovered, "peeked": npc_store.peeks(db, npc_id), "little_known": not discovered}


def _name_state(npc: dict[str, Any], found: dict[str, Any] | None, numbers: dict[int, int],
                since: str | None) -> dict[str, Any]:
    """``name`` (nulo enquanto a personagem não o descobriu), ``alias``, ``article``, ``descriptor``,
    ``name_found`` e ``name_new`` (descoberto pelo extrator depois da abertura anterior do Diário)."""
    known = found is not None and not npc["unnamed"]
    return {
        "name": npc["name"] if known else None,
        "alias": npc["alias"],
        "article": cast_engine.article(npc["gender"]),
        "descriptor": npc["descriptor"],
        "name_found": None if not known else {
            "scene_id": found["scene_id"], "scene_number": numbers.get(found["scene_id"] or -1),
            "message_id": found["message_id"], "source": found["source"], "how": found["how"],
            "created_at": found["created_at"],
        },
        "name_new": known and found["source"] == npc_store.NAME_BY_EXTRACTOR and _is_new(found["created_at"], since),
    }


def _card(npc: dict[str, Any], names: dict[str, str], present: set[str], discovery: dict[str, Any],
          name: dict[str, Any], *, since: str | None, knowledge_count: int,
          numbers: dict[int, int]) -> dict[str, Any]:
    return {
        "id": npc["id"],
        **name,
        "role": npc["role"],
        "gender": npc["gender"],
        "age": npc["age"],
        "attitude": npc["attitude"],
        "home_place_id": npc["home_place_id"],
        "home_place_name": names.get(npc["home_place_id"] or ""),
        "in_scene": npc["name_key"] in present,
        "last_seen_scene_id": npc["last_seen_scene_id"],
        "last_seen_scene_number": numbers.get(npc["last_seen_scene_id"] or -1),
        "last_seen_at": npc["last_seen_at"],
        "origin_scene_id": npc["origin_scene_id"],
        "origin_scene_number": numbers.get(npc["origin_scene_id"] or -1),
        "knowledge_count": knowledge_count,
        "new": _is_new(npc["created_at"], since),
        **discovery,
    }


def npcs_view(journey: OpenJourney, filter_: str = "todos") -> dict[str, Any]:
    """``{filter, npcs}``: os NPCs do Diário (``todos``, ``nesta_cena`` ou ``fora_da_cena``), do visto
    mais recentemente ao mais antigo. O nome só vem depois de descoberto."""
    if filter_ not in FILTERS:
        raise DiaryInvalid("filtro_invalido", f"O filtro deve ser um de: {', '.join(FILTERS)}.",
                           [{"field": "filter", "code": "filtro_invalido", "message": "Filtro desconhecido."}])
    db = journey.db
    names = engine.place_names(journey.world_content(), place_store.journey_places(db))
    present = _present_keys(journey)
    numbers = _scene_numbers(db)
    known = npc_store.names_found(db)
    counts = npc_store.knowledge_counts(db)
    since = npc_store.diary_marks(db)["since"]
    cards = [
        _card(n, names, present, _discovery_state(db, int(n["id"]), numbers),
              _name_state(n, known.get(int(n["id"])), numbers, since), since=since,
              knowledge_count=counts.get(int(n["id"]), 0), numbers=numbers)
        for n in npc_store.list_npcs(db)
    ]
    if filter_ == "nesta_cena":
        cards = [c for c in cards if c["in_scene"]]
    elif filter_ == "fora_da_cena":
        cards = [c for c in cards if not c["in_scene"]]
    return {"filter": filter_, "npcs": cards}


def _need_npc(journey: OpenJourney, npc_id: int, db: Any = None) -> dict[str, Any]:
    npc = npc_store.get_npc(db or journey.db, npc_id)
    if npc is None:
        raise StorageError("npc_nao_encontrado", "NPC não encontrado.")
    return npc


def _person(npc: dict[str, Any], known: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """Uma pessoa ligada a um registro do "O que sei" (o chip): o nome só depois de descoberto."""
    has_name = not npc["unnamed"] and int(npc["id"]) in known
    return {"id": npc["id"], "name": npc["name"] if has_name else None, "alias": npc["alias"],
            "article": cast_engine.article(npc["gender"])}


def _knowledge_item(item: dict[str, Any], numbers: dict[int, int], masker: Masker, since: str | None,
                    people: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": item["id"],
        "subject": masker.text(item["subject"]),
        "text": masker.text(item["text"]),
        **{k: item[k] for k in ("origin", "scene_id", "corrected", "created_at")},
        "scene_number": numbers.get(item["scene_id"] or -1),
        "people": people,
        "new": _is_new(item["created_at"], since),
    }


def npc_view(journey: OpenJourney, npc_id: int) -> dict[str, Any]:
    """``{npc}``: a ficha narrativa completa. **Todos os blocos vêm sempre** (com ``discovered``,
    ``peeked`` e ``little_known``): a interface esconde os blocos que a personagem ainda não descobriu,
    até o jogador espiar (decisão de 2026-11-30; item 2.9). O **nome** não: sem a descoberta, ``name`` é
    nulo e os textos trazem o identificador no lugar dele (não há espiar do nome)."""
    db = journey.db
    npc = _need_npc(journey, npc_id)
    names = engine.place_names(journey.world_content(), place_store.journey_places(db))
    scene = store.open_scene(db)
    board = board_service.current_board(journey, scene)
    masker = Masker.load(db)
    presence = None
    if board:
        presence = next((dict(p) for p in board["present"]
                         if not p.get("is_player") and cast_engine.name_key(p["name"]) == npc["name_key"]), None)
        if presence is not None:
            presence = {**presence, "name": masker.label(presence["name"]),
                        **{f: masker.text(presence[f]) for f in board_store.STATE_FIELDS}}
    numbers = _scene_numbers(db)
    known = npc_store.names_found(db)
    since = npc_store.diary_marks(db)["since"]
    linked = npc_store.knowledge_of(db, npc_id)
    people = npc_store.knowledge_people(db)
    by_id = {int(n["id"]): n for n in npc_store.list_npcs(db)}
    card = _card(npc, names, set() if presence is None else {npc["name_key"]},
                 _discovery_state(db, npc_id, numbers), _name_state(npc, known.get(npc_id), numbers, since),
                 since=since, knowledge_count=len(linked), numbers=numbers)
    return {
        "npc": {
            **card,
            "traits": npc["traits"],
            **{f: masker.text(npc[f]) for f in npc_store.SHEET_FIELDS},
            "sheet_source": npc["sheet_source"],
            "sheet_pending": npc["sheet_pending"],
            "corrected": npc["corrected"],
            "origin": npc["origin"],
            "created_at": npc["created_at"],
            "updated_at": npc["updated_at"],
            "presence": presence,  # o estado narrado no Quadro da Cena aberta, se ele está nela
            "memories": [{**m, "text": masker.text(m["text"]), "scene_number": numbers.get(m["scene_id"] or -1)}
                         for m in npc_store.memories(db, npc_id)],
            "knowledge": [
                _knowledge_item(k, numbers, masker, since,
                                [_person(by_id[i], known) for i in people.get(int(k["id"]), []) if i in by_id])
                for k in linked
            ],
            "notes": npc_store.notes(db, npc_id),
        }
    }


def knowledge_view(journey: OpenJourney) -> dict[str, Any]:
    """``{subjects: [{subject, items}]}``: o "O que sei", agrupado por assunto (ordem da primeira descoberta).
    Cada registro traz as pessoas ligadas (``people``) e ``new``."""
    db = journey.db
    groups: dict[str, dict[str, Any]] = {}
    numbers = _scene_numbers(db)
    masker = Masker.load(db)
    known = npc_store.names_found(db)
    people = npc_store.knowledge_people(db)
    by_id = {int(n["id"]): n for n in npc_store.list_npcs(db)}
    since = npc_store.diary_marks(db)["since"]
    for item in npc_store.knowledge(db):
        public = _knowledge_item(item, numbers, masker, since,
                                 [_person(by_id[i], known) for i in people.get(int(item["id"]), []) if i in by_id])
        key = cast_engine.name_key(public["subject"])
        group = groups.setdefault(key, {"subject": public["subject"], "items": []})
        group["items"].append({k: v for k, v in public.items() if k != "subject"})
    return {"subjects": list(groups.values())}


def notes_view(journey: OpenJourney) -> dict[str, Any]:
    return {"notes": npc_store.notes(journey.db)}


def names_found_view(db: Any) -> list[dict[str, Any]]:
    """As descobertas de nome feitas na Cena (pelo extrator), para a linha do chat "<personagem> descobriu um
    nome: Nessa (a jovem pastora)": ``[{message_id, scene_id, npc_id, name, alias, article, how, created_at}]``."""
    out = []
    npcs = {int(n["id"]): n for n in npc_store.list_npcs(db)}
    for npc_id, found in npc_store.names_found(db).items():
        npc = npcs.get(npc_id)
        if npc is None or npc["unnamed"] or found["source"] != npc_store.NAME_BY_EXTRACTOR:
            continue
        out.append({"message_id": found["message_id"], "scene_id": found["scene_id"], "npc_id": npc_id,
                    "name": npc["name"], "alias": npc["alias"], "article": cast_engine.article(npc["gender"]),
                    "how": found["how"], "created_at": found["created_at"]})
    return sorted(out, key=lambda f: (f["message_id"] or 0, f["npc_id"]))


def open_diary(journey: OpenJourney) -> dict[str, Any]:
    """Registra a abertura do Diário (marca "novo") → ``{opened_at, since}``: o que entrou depois de
    ``since`` (a abertura anterior; nulo na primeira) vem marcado como novo."""
    with journey.db.transaction() as tx:
        return npc_store.open_diary(tx, utc_now_iso())


# ------------------------------------------------------------------ Diário: escrita
def _text(errors: list[dict[str, str]], field_: str, value: Any, maximum: int, *, required: bool = False,
          single_line: bool = True) -> str | None:
    if not isinstance(value, str) or "\x00" in value:
        errors.append({"field": field_, "code": "tipo_invalido", "message": "Deve ser um texto."})
        return None
    text = " ".join(value.split()) if single_line else value.strip()
    if required and not text:
        errors.append({"field": field_, "code": "obrigatorio", "message": "Não pode ser vazio."})
        return None
    if len(text) > maximum:
        errors.append({"field": field_, "code": "muito_longo", "message": f"Deve ter até {maximum} caracteres."})
        return None
    return text


def _choice(errors: list[dict[str, str]], field_: str, value: Any, options: tuple[str, ...]) -> str | None:
    if value not in options:
        errors.append({"field": field_, "code": "valor_invalido", "message": f"Deve ser um de: {', '.join(options)}."})
        return None
    return value


def edit_npc(journey: OpenJourney, npc_id: int, body: dict[str, Any]) -> dict[str, Any]:
    """Correção da ficha pelo jogador (``EDITABLE_FIELDS``). Cada campo enviado fica marcado como
    corrigido: o Criador e o extrator nunca o sobrescrevem. Devolve ``{npc}``."""
    errors: list[dict[str, str]] = []
    changes: dict[str, Any] = {}
    for key, value in body.items():
        if key not in npc_store.EDITABLE_FIELDS:
            errors.append({"field": str(key)[:40], "code": "campo_desconhecido", "message": "Campo desconhecido."})
            continue
        if key == "role":
            got = _text(errors, key, value, npc_store.ROLE_MAX, required=True)
        elif key == "gender":
            got = _choice(errors, key, value, npc_store.GENDERS)
        elif key == "age":
            got = _choice(errors, key, value, npc_store.AGES)
        elif key == "attitude":
            got = _choice(errors, key, value, npc_store.ATTITUDES)
        elif key == "traits":
            if not isinstance(value, list) or len(value) > npc_store.TRAITS_MAX:
                errors.append({"field": key, "code": "tipo_invalido",
                               "message": f"Deve ser uma lista de até {npc_store.TRAITS_MAX} traços."})
                got = None
            else:
                items = [_text(errors, f"traits[{i}]", t, npc_store.TRAIT_MAX, required=True)
                         for i, t in enumerate(value)]
                got = None if any(i is None for i in items) else items
        else:
            got = _text(errors, key, value, npc_store.SHEET_LIMITS[key])
        if got is not None:
            changes[key] = got
    if errors:
        raise DiaryInvalid("ficha_invalida", "A ficha tem erros.", errors)
    if not changes:
        raise DiaryInvalid("nada_a_alterar", "Nenhum campo para alterar.")
    with journey.db.transaction() as tx:
        _need_npc(journey, npc_id, tx)
        npc_store.update_fields(tx, npc_id, changes, utc_now_iso())
    return npc_view(journey, npc_id)


def set_peek(journey: OpenJourney, npc_id: int, block: Any, peeked: Any) -> dict[str, Any]:
    """Espia (``peeked`` verdadeiro) ou esconde de novo um bloco no Diário. Só da interface (spoiler):
    não muda o que a personagem sabe nem o que o Narrador recebe. Devolve ``{npc}``."""
    errors = []
    if block not in npc_store.BLOCK_NAMES:
        errors.append({"field": "block", "code": "valor_invalido",
                       "message": f"Deve ser um de: {', '.join(npc_store.BLOCK_NAMES)}."})
    if not isinstance(peeked, bool):
        errors.append({"field": "peeked", "code": "tipo_invalido", "message": "Deve ser true ou false."})
    if errors:
        raise DiaryInvalid("valor_invalido", "O pedido para espiar tem erros.", errors)
    with journey.db.transaction() as tx:
        _need_npc(journey, npc_id, tx)
        npc_store.set_peek(tx, npc_id, block, peeked, utc_now_iso())
    return npc_view(journey, npc_id)


def _note_body(journey: OpenJourney, body: dict[str, Any], *, partial: bool, db: Any) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    out: dict[str, Any] = {}
    if "text" in body or not partial:
        text = _text(errors, "text", body.get("text"), npc_store.NOTE_MAX, required=True, single_line=False)
        if text is not None:
            out["text"] = text
    if "npc_id" in body:
        npc_id = body["npc_id"]
        if npc_id is not None and (isinstance(npc_id, bool) or not isinstance(npc_id, int)):
            errors.append({"field": "npc_id", "code": "tipo_invalido", "message": "Deve ser o id de um NPC ou nulo."})
        elif npc_id is not None and npc_store.get_npc(db, npc_id) is None:
            errors.append({"field": "npc_id", "code": "npc_nao_encontrado", "message": "NPC não encontrado."})
        else:
            out["npc_id"] = npc_id
    if errors:
        raise DiaryInvalid("anotacao_invalida", "A anotação tem erros.", errors)
    return out


def create_note(journey: OpenJourney, body: dict[str, Any]) -> dict[str, Any]:
    with journey.db.transaction() as tx:
        data = _note_body(journey, body, partial=False, db=tx)
        note_id = npc_store.insert_note(tx, data["text"], data.get("npc_id"), utc_now_iso())
        note = npc_store.get_note(tx, note_id)
    return {"note": note}


def update_note(journey: OpenJourney, note_id: int, body: dict[str, Any]) -> dict[str, Any]:
    with journey.db.transaction() as tx:
        note = npc_store.get_note(tx, note_id)
        if note is None:
            raise StorageError("anotacao_nao_encontrada", "Anotação não encontrada.")
        data = _note_body(journey, body, partial=True, db=tx)
        if not data:
            raise DiaryInvalid("nada_a_alterar", "Nenhum campo para alterar.")
        npc_store.update_note(tx, note_id, data.get("text", note["text"]), data.get("npc_id", note["npc_id"]),
                              utc_now_iso())
        note = npc_store.get_note(tx, note_id)
    return {"note": note}


def delete_note(journey: OpenJourney, note_id: int) -> dict[str, Any]:
    with journey.db.transaction() as tx:
        if not npc_store.delete_note(tx, note_id):
            raise StorageError("anotacao_nao_encontrada", "Anotação não encontrada.")
    return {"deleted": note_id}


__all__ = [
    "FILTERS",
    "MAKER_TIMEOUT_S",
    "PROFILES",
    "CastPlan",
    "DiaryInvalid",
    "cast_writer",
    "check_profile",
    "create_note",
    "delete_note",
    "edit_npc",
    "hide_unknown_names",
    "Masker",
    "name_known",
    "names_found_view",
    "open_diary",
    "ingredients_sheet",
    "knowledge_view",
    "mentioned_sheets",
    "notes_view",
    "npc_view",
    "npcs_view",
    "plan_cast",
    "preempt",
    "present_sheets",
    "resume",
    "roster",
    "set_peek",
    "update_note",
    "wait_idle",
]
