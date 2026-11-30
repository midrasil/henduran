"""NPCs, memórias dos NPCs e Diário do jogador no banco da Jornada (migração ``journey/0009``).

Funções de baixo nível, no molde de :mod:`henduran.storage.scene_board`: as de escrita recebem uma
transação já aberta; as de leitura aceitam o banco ou uma transação. Quem decide **o que** gravar é
o motor (o elenco em :mod:`henduran.services.npcs`, a ficha do Criador validada por
:mod:`henduran.narrative.npc_maker` e o extrator validado por :mod:`henduran.narrative.board`).

Só a parte **narrativa** da ficha (ADR-078, item 6; os Stats aguardam a fatia 3 do Astra).

**Correções do jogador.** A coluna ``corrected`` guarda a lista (JSON) dos campos que o jogador
editou; :func:`apply_sheet` (Criador) nunca sobrescreve esses campos. Memórias e fatos têm a coluna
``corrected`` por linha; o extrator só acrescenta linhas novas, nunca altera nem apaga as existentes.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, Protocol

from henduran.narrative.cast_tables import AGES, ATTITUDES, GENDERS
from henduran.storage.scene_board import name_key

if TYPE_CHECKING:
    from henduran.narrative.cast import Ingredients

NAME_MAX = 80
ROLE_MAX = 60
TRAIT_MAX = 40
TRAITS_MAX = 3  # o jogador pode editar até 3 traços (o sorteio dá 2)
SHEET_LIMITS: dict[str, int] = {
    "appearance": 500,
    "voice": 300,
    "sample_line": 300,
    "mannerisms": 300,
    "never_would": 300,
    "wants": 300,
    "fears": 300,
    "secret": 500,
    "state": 300,
}
SHEET_FIELDS = tuple(SHEET_LIMITS)
# Campos que o jogador pode corrigir (o nome não: ele é a chave do NPC no Quadro e no texto).
EDITABLE_FIELDS = ("role", "gender", "age", "attitude", "traits", *SHEET_FIELDS)
MEMORY_MAX = 200
SUBJECT_MAX = 80
KNOWLEDGE_MAX = 200
NOTE_MAX = 2000
CONFIDENCES = ("viu", "ouviu dizer", "suspeita")
ORIGINS = CONFIDENCES  # origem do que a personagem sabe ("O que sei")
SOURCE_TABLE = "tabela"
SOURCE_AGENT = "agente"
ORIGIN_CAST = "elenco"
ORIGIN_IMPROVISED = "improviso"
MEMORY_BY_EXTRACTOR = "extrator"
MEMORY_BY_PLAYER = "jogador"
# Blocos da ficha que a personagem descobre aos poucos (journey/0010; decisão de 2026-11-30).
BLOCKS: dict[str, tuple[str, ...]] = {
    "personalidade": ("traits", "voice", "mannerisms", "sample_line", "never_would"),
    "motivacoes": ("wants", "fears"),
    "segredo": ("secret",),
}
BLOCK_NAMES = tuple(BLOCKS)

_NPC_COLUMNS = (
    "id, name, name_key, role, gender, age, traits, attitude, home_place_id, "
    + ", ".join(SHEET_FIELDS)
    + ", sheet_source, sheet_pending, corrected, origin, origin_scene_id, origin_message_id, "
    "last_seen_scene_id, last_seen_at, created_at, updated_at"
)


class _Reader(Protocol):
    def query_one(self, sql: str, params: Any = ()) -> Any: ...
    def query_all(self, sql: str, params: Any = ()) -> list[Any]: ...


class _Writer(_Reader, Protocol):
    def execute(self, sql: str, params: Any = ()) -> int: ...


def _npc(row: Any) -> dict[str, Any]:
    out = dict(row)
    out["traits"] = json.loads(out["traits"])
    out["corrected"] = json.loads(out["corrected"])
    out["sheet_pending"] = bool(out["sheet_pending"])
    return out


# ------------------------------------------------------------------ leitura
def list_npcs(db: _Reader) -> list[dict[str, Any]]:
    """Todos os NPCs, do visto mais recentemente ao mais antigo (os nunca vistos por último)."""
    rows = db.query_all(
        f"SELECT {_NPC_COLUMNS} FROM npcs ORDER BY last_seen_at IS NULL, last_seen_at DESC, id DESC"
    )
    return [_npc(r) for r in rows]


def get_npc(db: _Reader, npc_id: int) -> dict[str, Any] | None:
    row = db.query_one(f"SELECT {_NPC_COLUMNS} FROM npcs WHERE id = ?", (npc_id,))
    return None if row is None else _npc(row)


def find_by_name(db: _Reader, name: str) -> dict[str, Any] | None:
    row = db.query_one(f"SELECT {_NPC_COLUMNS} FROM npcs WHERE name_key = ?", (name_key(name),))
    return None if row is None else _npc(row)


def by_names(db: _Reader, names: list[str]) -> list[dict[str, Any]]:
    """Os NPCs registrados com esses nomes, na ordem de ``names`` (os não registrados ficam de fora)."""
    found = []
    for name in names:
        npc = find_by_name(db, name)
        if npc is not None and all(n["id"] != npc["id"] for n in found):
            found.append(npc)
    return found


def pending_sheets(db: _Reader) -> list[dict[str, Any]]:
    """NPCs cuja ficha o Criador ainda deve escrever, na ordem de criação."""
    return [_npc(r) for r in db.query_all(f"SELECT {_NPC_COLUMNS} FROM npcs WHERE sheet_pending = 1 ORDER BY id")]


def memories(db: _Reader, npc_id: int, limit: int | None = None) -> list[dict[str, Any]]:
    """As memórias do NPC, da mais antiga à mais nova (``limit``: só as últimas)."""
    sql = ("SELECT id, npc_id, text, confidence, source, scene_id, message_id, corrected, created_at "
           "FROM npc_memories WHERE npc_id = ? ORDER BY id")
    rows = [{**dict(r), "corrected": bool(r["corrected"])} for r in db.query_all(sql, (npc_id,))]
    return rows[-limit:] if limit else rows


def knowledge(db: _Reader) -> list[dict[str, Any]]:
    rows = db.query_all(
        "SELECT id, subject, text, origin, scene_id, message_id, corrected, created_at FROM player_knowledge ORDER BY id"
    )
    return [{**dict(r), "corrected": bool(r["corrected"])} for r in rows]


def notes(db: _Reader, npc_id: int | None = None) -> list[dict[str, Any]]:
    if npc_id is None:
        rows = db.query_all("SELECT id, text, npc_id, created_at, updated_at FROM player_notes ORDER BY id")
    else:
        rows = db.query_all(
            "SELECT id, text, npc_id, created_at, updated_at FROM player_notes WHERE npc_id = ? ORDER BY id", (npc_id,)
        )
    return [dict(r) for r in rows]


def get_note(db: _Reader, note_id: int) -> dict[str, Any] | None:
    row = db.query_one("SELECT id, text, npc_id, created_at, updated_at FROM player_notes WHERE id = ?", (note_id,))
    return None if row is None else dict(row)


# ------------------------------------------------------------------ escrita: NPCs
def insert_npc(
    tx: _Writer,
    ingredients: Ingredients,
    *,
    origin: str,
    home_place_id: str | None,
    scene_id: int | None,
    message_id: int | None,
    pending: bool,
    now: str,
) -> int:
    """Grava um NPC novo com a ficha da reserva por tabela (quer, teme, trejeito) e devolve o id."""
    tx.execute(
        "INSERT INTO npcs (name, name_key, role, gender, age, traits, attitude, home_place_id, mannerisms, wants, "
        "fears, sheet_source, sheet_pending, origin, origin_scene_id, origin_message_id, last_seen_scene_id, "
        "last_seen_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            ingredients.name, name_key(ingredients.name), ingredients.role, ingredients.gender, ingredients.age,
            json.dumps(list(ingredients.traits), ensure_ascii=False), ingredients.attitude, home_place_id,
            ingredients.mannerism, ingredients.wants, ingredients.fears, SOURCE_TABLE, int(pending), origin,
            scene_id, message_id, scene_id, now if scene_id is not None else None, now, now,
        ),
    )
    return int(tx.query_one("SELECT last_insert_rowid()")[0])


def touch_seen(tx: _Writer, npc_id: int, scene_id: int, now: str) -> None:
    """Atualiza o "visto por último" do NPC."""
    tx.execute("UPDATE npcs SET last_seen_scene_id = ?, last_seen_at = ? WHERE id = ?", (scene_id, now, npc_id))


def apply_sheet(tx: _Writer, npc_id: int, sheet: dict[str, str], now: str) -> bool:
    """Grava a ficha validada do Criador, sem tocar nos campos corrigidos pelo jogador. ``False`` se o NPC não existe."""
    npc = get_npc(tx, npc_id)
    if npc is None:
        return False
    corrected = set(npc["corrected"])
    changes = {k: v for k, v in sheet.items() if k in ("role", *SHEET_FIELDS) and k not in corrected and v}
    sets = ", ".join(f"{k} = ?" for k in changes)
    tx.execute(
        f"UPDATE npcs SET {sets + ', ' if sets else ''}sheet_source = ?, sheet_pending = 0, updated_at = ? WHERE id = ?",
        (*changes.values(), SOURCE_AGENT, now, npc_id),
    )
    return True


def finish_with_table(tx: _Writer, npc_id: int, now: str) -> None:
    """O Criador não vai escrever a ficha (falha ou perfil leve): fica a reserva por tabela."""
    tx.execute("UPDATE npcs SET sheet_pending = 0, updated_at = ? WHERE id = ?", (now, npc_id))


def update_fields(tx: _Writer, npc_id: int, changes: dict[str, Any], now: str) -> None:
    """Grava a correção do jogador (já validada) e marca os campos como corrigidos."""
    npc = get_npc(tx, npc_id)
    assert npc is not None
    corrected = list(npc["corrected"])
    for key in changes:
        if key not in corrected:
            corrected.append(key)
    values = {k: (json.dumps(v, ensure_ascii=False) if k == "traits" else v) for k, v in changes.items()}
    sets = ", ".join(f"{k} = ?" for k in values)
    tx.execute(
        f"UPDATE npcs SET {sets}, corrected = ?, updated_at = ? WHERE id = ?",
        (*values.values(), json.dumps(corrected), now, npc_id),
    )


# ------------------------------------------------------------------ descobertas e espiados (journey/0010)
def discoveries(db: _Reader, npc_id: int) -> dict[str, dict[str, Any]]:
    """``{bloco: {scene_id, message_id, created_at}}``: os blocos que a personagem já descobriu."""
    rows = db.query_all(
        "SELECT block, scene_id, message_id, created_at FROM npc_discoveries WHERE npc_id = ? ORDER BY id", (npc_id,)
    )
    return {r["block"]: {k: r[k] for k in ("scene_id", "message_id", "created_at")} for r in rows}


def add_discovery(
    tx: _Writer, npc_id: int, block: str, *, scene_id: int | None, message_id: int | None, now: str
) -> bool:
    """Marca o bloco como descoberto (já descoberto: nada muda). ``True`` se gravou."""
    if tx.query_one("SELECT 1 FROM npc_discoveries WHERE npc_id = ? AND block = ?", (npc_id, block)):
        return False
    tx.execute(
        "INSERT INTO npc_discoveries (npc_id, block, scene_id, message_id, created_at) VALUES (?, ?, ?, ?, ?)",
        (npc_id, block, scene_id, message_id, now),
    )
    return True


def peeks(db: _Reader, npc_id: int) -> list[str]:
    """Os blocos que o jogador espiou no Diário (na ordem de :data:`BLOCK_NAMES`)."""
    got = {r["block"] for r in db.query_all("SELECT block FROM npc_peeks WHERE npc_id = ?", (npc_id,))}
    return [b for b in BLOCK_NAMES if b in got]


def set_peek(tx: _Writer, npc_id: int, block: str, peeked: bool, now: str) -> None:
    if peeked:
        tx.execute("INSERT OR IGNORE INTO npc_peeks (npc_id, block, created_at) VALUES (?, ?, ?)", (npc_id, block, now))
    else:
        tx.execute("DELETE FROM npc_peeks WHERE npc_id = ? AND block = ?", (npc_id, block))


# ------------------------------------------------------------------ escrita: memórias e fatos
def add_memory(
    tx: _Writer, npc_id: int, text: str, confidence: str, *, source: str, scene_id: int | None,
    message_id: int | None, now: str,
) -> bool:
    """Acrescenta uma memória ao NPC; o mesmo texto (normalizado) não entra duas vezes. ``True`` se gravou."""
    key = name_key(text)
    if any(name_key(m["text"]) == key for m in memories(tx, npc_id)):
        return False
    tx.execute(
        "INSERT INTO npc_memories (npc_id, text, confidence, source, scene_id, message_id, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (npc_id, text, confidence, source, scene_id, message_id, now),
    )
    return True


def add_knowledge(
    tx: _Writer, subject: str, text: str, origin: str, *, scene_id: int | None, message_id: int | None, now: str,
) -> bool:
    """Acrescenta um fato ao "O que sei"; o mesmo assunto e texto (normalizados) não entram duas vezes."""
    pair = (name_key(subject), name_key(text))
    if any((name_key(k["subject"]), name_key(k["text"])) == pair for k in knowledge(tx)):
        return False
    tx.execute(
        "INSERT INTO player_knowledge (subject, text, origin, scene_id, message_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (subject, text, origin, scene_id, message_id, now),
    )
    return True


def undo_message(tx: _Writer, message_id: int) -> dict[str, int]:
    """Desfaz o que a resposta ``message_id`` registrou (regenerar): descobertas, memórias, fatos e NPCs improvisados.

    Um improvisado só é apagado se o jogador não o corrigiu, não o anotou e ele não tem memórias de
    outras respostas; senão, fica (sem a resposta de origem). Devolve as contagens apagadas.
    """
    out = {
        "discoveries": tx.execute("DELETE FROM npc_discoveries WHERE message_id = ?", (message_id,)),
        "memories": tx.execute("DELETE FROM npc_memories WHERE message_id = ? AND corrected = 0", (message_id,)),
        "knowledge": tx.execute("DELETE FROM player_knowledge WHERE message_id = ? AND corrected = 0", (message_id,)),
        "npcs": 0,
    }
    for row in tx.query_all("SELECT id, corrected FROM npcs WHERE origin_message_id = ?", (message_id,)):
        npc_id = int(row["id"])
        busy = (
            json.loads(row["corrected"])
            or tx.query_one("SELECT 1 FROM player_notes WHERE npc_id = ?", (npc_id,))
            or tx.query_one("SELECT 1 FROM npc_memories WHERE npc_id = ?", (npc_id,))
        )
        if busy:
            tx.execute("UPDATE npcs SET origin_message_id = NULL WHERE id = ?", (npc_id,))
        else:
            tx.execute("DELETE FROM npcs WHERE id = ?", (npc_id,))
            out["npcs"] += 1
    return out


# ------------------------------------------------------------------ escrita: anotações
def insert_note(tx: _Writer, text: str, npc_id: int | None, now: str) -> int:
    tx.execute("INSERT INTO player_notes (text, npc_id, created_at, updated_at) VALUES (?, ?, ?, ?)",
               (text, npc_id, now, now))
    return int(tx.query_one("SELECT last_insert_rowid()")[0])


def update_note(tx: _Writer, note_id: int, text: str, npc_id: int | None, now: str) -> None:
    tx.execute("UPDATE player_notes SET text = ?, npc_id = ?, updated_at = ? WHERE id = ?", (text, npc_id, now, note_id))


def delete_note(tx: _Writer, note_id: int) -> bool:
    return tx.execute("DELETE FROM player_notes WHERE id = ?", (note_id,)) > 0


__all__ = [
    "AGES",
    "ATTITUDES",
    "BLOCKS",
    "BLOCK_NAMES",
    "CONFIDENCES",
    "EDITABLE_FIELDS",
    "GENDERS",
    "KNOWLEDGE_MAX",
    "MEMORY_MAX",
    "NAME_MAX",
    "NOTE_MAX",
    "ORIGINS",
    "ROLE_MAX",
    "SHEET_FIELDS",
    "SHEET_LIMITS",
    "SUBJECT_MAX",
    "add_knowledge",
    "add_memory",
    "apply_sheet",
    "by_names",
    "delete_note",
    "find_by_name",
    "finish_with_table",
    "get_note",
    "get_npc",
    "insert_note",
    "insert_npc",
    "knowledge",
    "list_npcs",
    "memories",
    "notes",
    "pending_sheets",
    "add_discovery",
    "discoveries",
    "peeks",
    "set_peek",
    "touch_seen",
    "undo_message",
    "update_fields",
    "update_note",
]
