"""Quadro da Cena no banco da Jornada (migração ``journey/0008``; ADR-078, itens 2 e 3).

Funções de baixo nível: as de escrita recebem uma transação já aberta (a do chamador); as de
leitura aceitam o banco ou uma transação. Quem decide **o que** gravar é o motor
(:mod:`henduran.narrative.board` valida a proposta do extrator e
:mod:`henduran.services.scene_board` aplica); o texto do Narrador nunca chega aqui direto.

O Quadro é um dicionário::

    {"scene_id", "place", "moment", "weather", "message_id", "revision", "updated_at",
     "present": [{"name", "is_player", "posture", "position", "holding", "mood", "corrected"}],
     "threads": [{"id", "text", "status", "corrected"}]}

``present`` sai na ordem de entrada (o jogador primeiro, no Quadro inicial) e ``threads`` na
ordem do id, abertos e resolvidos. A procedência é sempre :data:`PROVENANCE` ("narrada").
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any, Protocol

PROVENANCE = "narrada"
THREAD_OPEN = "aberto"
THREAD_RESOLVED = "resolvido"
PLACE_MAX = 200
MOMENT_MAX = 120
WEATHER_MAX = 120
NAME_MAX = 200  # o nome do personagem vai até 200 (journey/0002)
POSTURE_MAX = 80
POSITION_MAX = 120
HOLDING_MAX = 120
MOOD_MAX = 80
THREAD_MAX = 200
STATE_FIELDS = ("posture", "position", "holding", "mood")
PLAYER_FALLBACK_NAME = "Personagem do jogador"

_PRESENCE_COLUMNS = "name, is_player, posture, position, holding, mood, corrected"


class _Reader(Protocol):
    def query_one(self, sql: str, params: Any = ()) -> Any: ...
    def query_all(self, sql: str, params: Any = ()) -> list[Any]: ...


class _Writer(_Reader, Protocol):
    def execute(self, sql: str, params: Any = ()) -> int: ...


def name_key(name: str) -> str:
    """Chave de comparação de nomes: espaços normalizados, sem diferenciar maiúsculas."""
    return " ".join(name.split()).casefold()


# ------------------------------------------------------------------ montagem
def initial_board(
    *,
    scene_id: int | None,
    player_name: str | None,
    participants: Iterable[str],
    place: str | None,
    moment: str | None,
) -> dict[str, Any]:
    """Quadro inicial de uma Cena: o jogador, os participantes da proposta, o lugar e o período.

    Não grava nada. Participantes repetidos (ou com o nome do jogador) entram uma vez só.
    """
    player = " ".join((player_name or "").split())[:NAME_MAX] or PLAYER_FALLBACK_NAME
    present = [_person(player, is_player=True)]
    seen = {name_key(player)}
    for raw in participants:
        name = " ".join(str(raw).split())[:NAME_MAX]
        if name and name_key(name) not in seen:
            seen.add(name_key(name))
            present.append(_person(name))
    return {
        "scene_id": scene_id,
        "place": " ".join((place or "").split())[:PLACE_MAX],
        "moment": " ".join((moment or "").split())[:MOMENT_MAX],
        "weather": "",
        "message_id": None,
        "revision": 0,
        "updated_at": None,
        "present": present,
        "threads": [],
    }


def _person(name: str, *, is_player: bool = False) -> dict[str, Any]:
    return {"name": name, "is_player": is_player, "posture": "", "position": "", "holding": "", "mood": "",
            "corrected": False}


def player_name(db: _Reader) -> str | None:
    """O nome do personagem do jogador (``None`` sem personagem)."""
    row = db.query_one("SELECT name FROM character")
    return None if row is None else row[0]


# ------------------------------------------------------------------ leitura
def load_board(db: _Reader, scene_id: int) -> dict[str, Any] | None:
    """O Quadro gravado da Cena, ou ``None`` se ela ainda não tem Quadro."""
    row = db.query_one(
        "SELECT scene_id, place, moment, weather, message_id, revision, updated_at FROM scene_board WHERE scene_id = ?",
        (scene_id,),
    )
    if row is None:
        return None
    board = dict(row)
    board["present"] = [
        {**dict(r), "is_player": bool(r["is_player"]), "corrected": bool(r["corrected"])}
        for r in db.query_all(
            f"SELECT {_PRESENCE_COLUMNS} FROM scene_presence WHERE scene_id = ? ORDER BY id", (scene_id,)
        )
    ]
    board["threads"] = [
        {**dict(r), "corrected": bool(r["corrected"])}
        for r in db.query_all(
            "SELECT id, text, status, corrected FROM scene_threads WHERE scene_id = ? ORDER BY id", (scene_id,)
        )
    ]
    return board


def load_undo(db: _Reader, scene_id: int) -> dict[str, Any] | None:
    """``{message_id, data, created_at}``: o estado anterior à última atualização, ou ``None``."""
    row = db.query_one("SELECT message_id, data, created_at FROM scene_board_undo WHERE scene_id = ?", (scene_id,))
    if row is None:
        return None
    return {"message_id": int(row["message_id"]), "data": json.loads(row["data"]), "created_at": row["created_at"]}


def snapshot(board: dict[str, Any]) -> dict[str, Any]:
    """O estado do Quadro que o desfazer guarda (sem ``revision`` nem ``updated_at``)."""
    return {
        "place": board["place"],
        "moment": board["moment"],
        "weather": board["weather"],
        "message_id": board.get("message_id"),
        "present": [{k: p[k] for k in ("name", "is_player", *STATE_FIELDS, "corrected")} for p in board["present"]],
        "threads": [{k: t[k] for k in ("id", "text", "status", "corrected")} for t in board["threads"]],
    }


# ------------------------------------------------------------------ escrita
def write_board(tx: _Writer, scene_id: int, state: dict[str, Any], *, now: str) -> int:
    """Grava ``state`` como o Quadro inteiro da Cena (cria a linha se preciso) e devolve a nova revisão.

    As linhas de presença e os fios são trocados pelos de ``state``; fios com ``id`` mantêm o id
    (o extrator se refere a eles pelo número), os novos (``id`` nulo) recebem um.
    """
    current = tx.query_one("SELECT revision FROM scene_board WHERE scene_id = ?", (scene_id,))
    revision = 0 if current is None else int(current[0]) + 1
    if current is None:
        tx.execute(
            "INSERT INTO scene_board (scene_id, place, moment, weather, message_id, revision, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (scene_id, state["place"], state["moment"], state["weather"], state.get("message_id"), revision, now),
        )
    else:
        tx.execute(
            "UPDATE scene_board SET place = ?, moment = ?, weather = ?, message_id = ?, revision = ?, updated_at = ? "
            "WHERE scene_id = ?",
            (state["place"], state["moment"], state["weather"], state.get("message_id"), revision, now, scene_id),
        )
    tx.execute("DELETE FROM scene_presence WHERE scene_id = ?", (scene_id,))
    for p in state["present"]:
        tx.execute(
            f"INSERT INTO scene_presence (scene_id, {_PRESENCE_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (scene_id, p["name"], int(bool(p["is_player"])), p["posture"], p["position"], p["holding"], p["mood"],
             int(bool(p["corrected"]))),
        )
    tx.execute("DELETE FROM scene_threads WHERE scene_id = ?", (scene_id,))
    for t in state["threads"]:
        tx.execute(
            "INSERT INTO scene_threads (id, scene_id, text, status, corrected) VALUES (?, ?, ?, ?, ?)",
            (t.get("id"), scene_id, t["text"], t["status"], int(bool(t["corrected"]))),
        )
    return revision


def save_undo(tx: _Writer, scene_id: int, message_id: int, data: dict[str, Any], *, now: str) -> None:
    tx.execute(
        "INSERT INTO scene_board_undo (scene_id, message_id, data, created_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (scene_id) DO UPDATE SET message_id = excluded.message_id, data = excluded.data, "
        "created_at = excluded.created_at",
        (scene_id, message_id, json.dumps(data, ensure_ascii=False), now),
    )


def public_board(board: dict[str, Any] | None) -> dict[str, Any] | None:
    """O Quadro como a API o entrega (com a procedência)."""
    if board is None:
        return None
    return {
        "scene_id": board["scene_id"],
        "provenance": PROVENANCE,
        "place": board["place"],
        "moment": board["moment"],
        "weather": board["weather"],
        "message_id": board.get("message_id"),
        "updated_at": board.get("updated_at"),
        "present": [dict(p) for p in board["present"]],
        "threads": [dict(t) for t in board["threads"]],
    }


__all__ = [
    "PROVENANCE",
    "STATE_FIELDS",
    "THREAD_OPEN",
    "THREAD_RESOLVED",
    "initial_board",
    "load_board",
    "load_undo",
    "name_key",
    "player_name",
    "public_board",
    "save_undo",
    "snapshot",
    "write_board",
]
