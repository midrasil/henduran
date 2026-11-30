"""Elenco da Cena e sorteio dos ingredientes de NPCs (``docs/main/design/elenco-da-cena.md``; ADR-080, itens 3 e 5).

Puro (sem banco nem provedor). O motor monta o elenco **por código**: reaproveita quem já existe
e sorteia o resto pelas tabelas de :mod:`henduran.narrative.cast_tables`. A ficha narrativa é
escrita depois pelo agente Criador de NPCs (:mod:`henduran.narrative.npc_maker`); sem ele (perfil
leve ou falha), vale a reserva por tabela já sorteada aqui (quer, teme e um trejeito).

**Semente**: semente da Jornada + id da Cena (:func:`scene_rng`). A Jornada não tem uma semente
gravada; a semente dela é derivada do id (UUID) da Jornada por SHA-256 (:func:`journey_seed`), que
é estável entre execuções (o ``hash`` do Python não é). A mesma Cena sorteia sempre o mesmo elenco.

**Elenco** (:func:`plan_cast`): alvo de :data:`CAST_TARGET` NPCs, no máximo :data:`CAST_MAX`, na
ordem: participantes da proposta (os que já existem e, depois, os novos com o nome da proposta),
NPCs ligados ao lugar da Cena (o visto mais recentemente primeiro) e NPCs novos sorteados. Os
participantes enchem até o máximo; os do lugar e os sorteados, só até o alvo.
"""

from __future__ import annotations

import hashlib
import random
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from henduran.narrative import cast_tables as T
from henduran.worldgen.generator import make_name

CAST_TARGET = 2
CAST_MAX = 3


def name_key(name: str) -> str:
    """Chave de comparação de nomes (a mesma do Quadro): espaços normalizados, sem diferenciar maiúsculas."""
    return " ".join(name.split()).casefold()


def _fold(text: str) -> str:
    """Sem acentos e em minúsculas (para casar o tipo livre de um lugar com os tipos das tabelas)."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


# ------------------------------------------------------------------ sementes
def journey_seed(journey_id: str) -> int:
    """Semente estável da Jornada, derivada do id (a Jornada não grava uma semente própria)."""
    return int.from_bytes(hashlib.sha256(journey_id.encode("utf-8")).digest()[:8], "big")


def scene_rng(journey_id: str, scene_id: int | None, extra: str = "") -> random.Random:
    """Gerador do elenco da Cena: semente da Jornada + id da Cena (+ ``extra``, para um improvisado)."""
    return random.Random(f"{journey_seed(journey_id)}:{scene_id}:{extra}")


# ------------------------------------------------------------------ tipo de lugar e papel
_TYPE_PATTERNS = [
    (key, re.compile(rf"(?<![a-z]){re.escape(_fold(key))}")) for key in T.ROLES_BY_PLACE_TYPE if key != T.GENERIC
]


def place_type_key(place_type: str | None) -> str:
    """O tipo das tabelas para o tipo do lugar: o próprio (lugares do Mundo) ou o primeiro tipo cuja
    palavra-chave aparece no tipo livre (lugares da Jornada); sem correspondência, :data:`GENERIC`."""
    text = _fold(place_type or "")
    if not text:
        return T.GENERIC
    for key, _ in _TYPE_PATTERNS:
        if text == _fold(key):
            return key
    for key, pattern in _TYPE_PATTERNS:
        if pattern.search(text):
            return key
    return T.GENERIC


def role_in_text(text: str) -> str | None:
    """Um papel das tabelas citado no texto (ex.: o participante "o mercador"), o mais longo primeiro."""
    folded = _fold(text)
    for role in sorted(T.ALL_ROLES, key=len, reverse=True):
        if re.search(rf"(?<![a-z]){re.escape(_fold(role))}(?![a-z])", folded):
            return role
    return None


def base_role(role: str) -> str:
    """O papel na forma das tabelas (o masculino, quando há par; os papéis no feminino das tabelas ficam)."""
    key = " ".join(role.split()).casefold()
    if key in T.FEMININE_ROLES or key not in T.ROLE_MASCULINE_FORMS:
        return key
    return T.ROLE_MASCULINE_FORMS[key]


def role_for_gender(role: str, gender: str) -> str:
    """O papel concordando com o gênero, pelos pares de :data:`~henduran.narrative.cast_tables.ROLE_FEMININE_FORMS`
    (lavrador → lavradora; curandeira → curandeiro). Sem par conhecido, o papel fica como está."""
    key = " ".join(role.split()).casefold()
    if gender == T.WOMAN and key in T.ROLE_FEMININE_FORMS:
        return T.ROLE_FEMININE_FORMS[key]
    if gender == T.MAN and key in T.ROLE_MASCULINE_FORMS:
        return T.ROLE_MASCULINE_FORMS[key]
    return role


# ------------------------------------------------------------------ sorteio de um NPC
@dataclass(frozen=True)
class Ingredients:
    """O que o motor sorteia para um NPC novo (seções 2 a 6). Sem nenhum valor de regra."""

    name: str
    role: str
    gender: str
    age: str
    traits: tuple[str, ...]
    attitude: str
    wants: str
    fears: str
    mannerism: str


def _weighted(rng: random.Random, pairs: tuple[tuple[str, int], ...]) -> str:
    values = [v for v, _ in pairs]
    weights = [w for _, w in pairs]
    return rng.choices(values, weights=weights, k=1)[0]


def draw_traits(rng: random.Random) -> tuple[str, ...]:
    """Dois eixos diferentes e um polo de cada (seção 4)."""
    axes = rng.sample(T.TRAIT_AXES, T.TRAITS_PER_NPC)
    return tuple(rng.choice((a, b)) for _, a, b in axes)


def draw_npc(
    rng: random.Random,
    *,
    used_names: set[str],
    place_type: str | None,
    taken_roles: Iterable[str] = (),
    name: str | None = None,
    role: str | None = None,
    gender: str | None = None,
) -> Ingredients:
    """Sorteia um NPC novo. ``name``/``role``/``gender`` fixos (participante da proposta, improvisado com o
    gênero claro no texto) não são sorteados.

    ``used_names`` (chaves de :func:`name_key`) recebe o nome escolhido: o nome sorteado por
    :func:`make_name` é único na Jornada. O papel evita, quando der, os de ``taken_roles``. O papel
    final concorda com o gênero quando há par conhecido (:func:`role_for_gender`).
    """
    if role is None:
        options = T.ROLES_BY_PLACE_TYPE[place_type_key(place_type)]
        taken = {base_role(r) for r in taken_roles if r}
        free = [r for r in options if r not in taken] or list(options)
        role = rng.choice(free)
    age = T.FIXED_AGE_BY_ROLE.get(base_role(role)) or _weighted(rng, T.AGE_WEIGHTS)
    if gender not in T.GENDERS:
        gender = T.WOMAN if base_role(role) in T.FEMININE_ROLES else rng.choice(T.GENDERS)
    role = role_for_gender(role, gender)
    traits = draw_traits(rng)
    attitude = _weighted(rng, T.ATTITUDE_WEIGHTS)
    wants = rng.choice(T.WANTS)
    fears = rng.choice(T.FEARS)
    mannerism = rng.choice(T.MANNERISMS)
    if name is None:
        name = make_name(rng, used_names)  # já registra a chave em used_names
    else:
        used_names.add(name_key(name))
    return Ingredients(name=name, role=role, gender=gender, age=age, traits=traits, attitude=attitude,
                       wants=wants, fears=fears, mannerism=mannerism)


# ------------------------------------------------------------------ elenco
@dataclass(frozen=True)
class CastMember:
    """Um NPC do elenco: um que já existe (``npc_id``) ou um novo (``new``)."""

    name: str
    npc_id: int | None = None
    new: Ingredients | None = None
    from_participant: bool = False


def _recent_first(npc: Mapping[str, Any]) -> tuple[str, int]:
    return (npc.get("last_seen_at") or "", int(npc["id"]))


def plan_cast(
    rng: random.Random,
    *,
    participants: Iterable[str],
    npcs: Iterable[Mapping[str, Any]],
    place_id: str | None,
    place_type: str | None,
    player_name: str | None,
    target: int = CAST_TARGET,
    maximum: int = CAST_MAX,
) -> list[CastMember]:
    """Monta o elenco (seção 1). ``npcs``: os NPCs registrados (``id``, ``name``, ``role``,
    ``home_place_id``, ``last_seen_at``). Não grava nada."""
    registry = {name_key(n["name"]): n for n in npcs}
    used_names = set(registry)
    player_key = name_key(player_name) if player_name else None
    if player_key:
        used_names.add(player_key)
    cast: list[CastMember] = []
    in_cast: set[str] = set()

    def add(member: CastMember) -> None:
        cast.append(member)
        in_cast.add(name_key(member.name))

    # 1. Participantes da proposta: primeiro os que já existem, depois os novos (com o nome da proposta).
    cited = []
    for raw in participants:
        name = " ".join(str(raw).split())
        key = name_key(name)
        if name and key != player_key and key not in {name_key(c) for c in cited}:
            cited.append(name)
    for name in cited:
        if len(cast) < maximum and name_key(name) in registry:
            npc = registry[name_key(name)]
            add(CastMember(name=npc["name"], npc_id=int(npc["id"]), from_participant=True))
    for name in cited:
        if len(cast) < maximum and name_key(name) not in registry and name_key(name) not in in_cast:
            roles = [m.new.role for m in cast if m.new] + [registry[k].get("role") or "" for k in in_cast if k in registry]
            ingredients = draw_npc(rng, used_names=used_names, place_type=place_type, taken_roles=roles, name=name,
                                   role=role_in_text(name))
            add(CastMember(name=name, new=ingredients, from_participant=True))
    # 2. NPCs ligados ao lugar, o visto mais recentemente primeiro.
    if place_id:
        local = sorted((n for n in registry.values() if n.get("home_place_id") == place_id), key=_recent_first,
                       reverse=True)
        for npc in local:
            if len(cast) >= target:
                break
            if name_key(npc["name"]) not in in_cast:
                add(CastMember(name=npc["name"], npc_id=int(npc["id"])))
    # 3. NPCs novos sorteados, até o alvo.
    while len(cast) < target:
        roles = [m.new.role for m in cast if m.new] + [registry[k].get("role") or "" for k in in_cast if k in registry]
        ingredients = draw_npc(rng, used_names=used_names, place_type=place_type, taken_roles=roles)
        add(CastMember(name=ingredients.name, new=ingredients))
    return cast


__all__ = [
    "CAST_MAX",
    "CAST_TARGET",
    "CastMember",
    "Ingredients",
    "draw_npc",
    "draw_traits",
    "journey_seed",
    "name_key",
    "place_type_key",
    "base_role",
    "plan_cast",
    "role_for_gender",
    "role_in_text",
    "scene_rng",
]
