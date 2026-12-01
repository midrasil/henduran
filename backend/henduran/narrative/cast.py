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

**Nome, identificador e descrição** (``09-tela-da-jornada.md``, item 2.9; rodada 3 dos NPCs): cada
participante da proposta é ``{name, alias, descriptor}`` (:class:`Participant`); ``name`` vazio = a
personagem não sabe o nome. O motor **nunca** grava a descrição como nome: sem nome, sorteia o nome real
(:func:`make_name`), guarda a frase como ``descriptor`` e o nome fica **não descoberto**; o participante
que já traz o nome fica com ele, descoberto desde o início. Os sorteados sem participante também ficam
com o nome não descoberto (o identificador é o papel). O identificador (:func:`normalize_alias`) fica em
minúscula, sem artigo, com até :data:`ALIAS_MAX` caracteres ("desconhecido" quando falta) e é único na
Jornada (:func:`unique_alias`: " 2", " 3"... em colisão). O artigo a/o vem do gênero sorteado
(:func:`article`).
"""

from __future__ import annotations

import hashlib
import random
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from henduran.narrative import cast_tables as T
from henduran.worldgen.generator import make_name

CAST_TARGET = 2
CAST_MAX = 3
ALIAS_MAX = 24  # identificador curto (decisão do planejador: cerca de 24 caracteres)
ALIAS_FALLBACK = "desconhecido"  # 09-tela-da-jornada.md, item 2.9
DESCRIPTOR_MAX = 200
NAME_MAX = 80
ARTICLES = ("o", "a", "os", "as", "um", "uma", "uns", "umas")
CONNECTORS = ("de", "da", "do", "das", "dos", "e")
_PUNCTUATION = ".,;:!?…\"'“”‘’()[]«»-—–"


def name_key(name: str) -> str:
    """Chave de comparação de nomes (a mesma do Quadro): espaços normalizados, sem diferenciar maiúsculas."""
    return " ".join(name.split()).casefold()


def _fold(text: str) -> str:
    """Sem acentos e em minúsculas (para casar o tipo livre de um lugar com os tipos das tabelas)."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


# ------------------------------------------------------------------ nome, identificador e descrição
def looks_descriptive(text: str) -> bool:
    """Se o texto é uma descrição, não um nome (a mesma regra da migração ``journey/0011``): começa por
    letra minúscula, ou por artigo, ou tem 5 palavras ou mais, ou tem alguma palavra em minúscula além
    de "de", "da", "do", "das", "dos" e "e". "Osvaldo" e "Mestre Aldo da Ponte" são nomes; "o ferreiro",
    "Uma figura de teste" e "Ouvidos pesados rumoreando" são descrições."""
    words = text.split()
    if not words:
        return False
    if words[0][0].islower() or len(words) >= 5:
        return True
    if len(words) > 1 and words[0].casefold() in ARTICLES:
        return True
    return any(w[0].islower() for w in words[1:] if w not in CONNECTORS)


def normalize_alias(text: str | None) -> str:
    """O identificador curto: minúscula, sem artigo no começo nem pontuação, palavras inteiras até
    :data:`ALIAS_MAX` caracteres e sem conector no fim; vazio → :data:`ALIAS_FALLBACK`."""
    words = [w.strip(_PUNCTUATION) for w in " ".join(str(text or "").split()).lower().split()]
    words = [w for w in words if w]
    while len(words) > 1 and words[0] in ARTICLES:
        words.pop(0)
    out: list[str] = []
    for w in words:
        if len(" ".join([*out, w])) > ALIAS_MAX:
            break
        out.append(w)
    if not out and words:
        out = [words[0][:ALIAS_MAX]]
    while out and out[-1] in CONNECTORS:
        out.pop()
    return " ".join(out) or ALIAS_FALLBACK


def unique_alias(base: str, taken: set[str]) -> str:
    """``base`` se estiver livre; senão ``base 2``, ``base 3``... (cortando ``base`` para caber em
    :data:`ALIAS_MAX`). Determinístico; a migração ``journey/0011`` usa a mesma regra."""
    if base not in taken:
        return base
    n = 2
    while True:
        suffix = f" {n}"
        candidate = base[: ALIAS_MAX - len(suffix)].rstrip() + suffix
        if candidate not in taken:
            return candidate
        n += 1


def article(gender: str | None) -> str:
    """O artigo do identificador, derivado do gênero sorteado ("a jovem pastora", "o ferreiro")."""
    return "a" if gender == T.WOMAN else "o"


@dataclass(frozen=True)
class Participant:
    """Um participante da proposta da Cena: ``name`` (vazio = a personagem não sabe), ``alias`` e ``descriptor``."""

    name: str = ""
    alias: str = ""
    descriptor: str = ""

    @property
    def label(self) -> str:
        """Como a interface e os prompts o chamam: o nome, se conhecido; senão o identificador."""
        return self.name or self.alias or normalize_alias(self.descriptor)

    @property
    def key(self) -> str:
        return name_key(self.name) if self.name else "~" + self.alias + "|" + name_key(self.descriptor)

    def to_json(self) -> dict[str, str]:
        return {"name": self.name, "alias": self.alias, "descriptor": self.descriptor}


def as_participant(raw: Any) -> Participant | None:
    """Normaliza um participante gravado ou proposto: objeto ``{name, alias, descriptor}`` (rodada 3) ou
    texto solto (propostas e Cenas antigas: texto descritivo vira ``descriptor``; senão, é o nome). Um
    ``name`` que é descrição (:func:`looks_descriptive`) vira ``descriptor``: o motor nunca o grava como
    nome. ``None`` se não sobra nada."""
    if isinstance(raw, Participant):
        return raw
    if isinstance(raw, str):
        text = " ".join(raw.split())[:DESCRIPTOR_MAX]
        if not text:
            return None
        if looks_descriptive(text):
            return Participant(alias=normalize_alias(text), descriptor=text)
        return Participant(name=text[:NAME_MAX])
    if not isinstance(raw, Mapping):
        return None
    name = " ".join(str(raw.get("name") or "").split())[:NAME_MAX]
    alias = " ".join(str(raw.get("alias") or "").split())
    descriptor = " ".join(str(raw.get("descriptor") or "").split())[:DESCRIPTOR_MAX]
    if name and looks_descriptive(name):
        descriptor = descriptor or name
        name = ""
    if not (name or alias or descriptor):
        return None
    if alias:
        alias = normalize_alias(alias)
    elif not name:
        alias = normalize_alias(descriptor)
    return Participant(name=name, alias=alias, descriptor=descriptor)


def participants_of(items: Iterable[Any] | None) -> list[Participant]:
    """Os participantes normalizados (os vazios ficam de fora)."""
    return [p for p in (as_participant(raw) for raw in items or ()) if p is not None]


def participant_labels(items: Iterable[Any] | None) -> list[str]:
    """Os participantes como texto: o nome, ou o identificador quando o nome não é conhecido."""
    return [p.label for p in participants_of(items)]


def participants_json(items: Iterable[Any] | None) -> list[dict[str, str]]:
    """Os participantes no formato gravado em ``scenes`` e ``scene_proposals`` (rodada 3)."""
    return [p.to_json() for p in participants_of(items)]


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


def role_and_gender_in_text(text: str) -> tuple[str | None, str | None]:
    """O papel citado no texto, inclusive na forma do outro gênero ("uma jovem pastora" → ``("pastora",
    "mulher")``), e o gênero que a palavra deixa claro (só quando o papel tem par masculino/feminino)."""
    folded = _fold(text)
    forms = {r: None for r in T.ALL_ROLES}
    forms.update({f: T.WOMAN for f in T.ROLE_FEMININE_FORMS.values()})
    forms.update({m: T.MAN for m in T.ROLE_FEMININE_FORMS if m not in T.FEMININE_ROLES})
    for role in sorted(forms, key=len, reverse=True):
        if re.search(rf"(?<![a-z]){re.escape(_fold(role))}(?![a-z])", folded):
            return role, forms[role]
    return None, None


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
    """Um NPC do elenco: um que já existe (``npc_id``) ou um novo (``new``).

    ``name`` é o nome real (a chave do NPC no Quadro); ``name_known``, se a personagem já o sabe (só nos
    novos; os existentes guardam a descoberta no banco). ``alias`` e ``descriptor``: o identificador e a
    frase da Cena. ``participant``: a chave (:attr:`Participant.key`) do participante de onde ele veio."""

    name: str
    npc_id: int | None = None
    new: Ingredients | None = None
    from_participant: bool = False
    alias: str = ""
    descriptor: str = ""
    name_known: bool = True
    participant: str | None = field(default=None, compare=False)


def _recent_first(npc: Mapping[str, Any]) -> tuple[str, int]:
    return (npc.get("last_seen_at") or "", int(npc["id"]))


def plan_cast(
    rng: random.Random,
    *,
    participants: Iterable[Any],
    npcs: Iterable[Mapping[str, Any]],
    place_id: str | None,
    place_type: str | None,
    player_name: str | None,
    target: int = CAST_TARGET,
    maximum: int = CAST_MAX,
) -> list[CastMember]:
    """Monta o elenco (seção 1). ``participants``: os da proposta (:func:`as_participant`). ``npcs``: os
    NPCs registrados (``id``, ``name``, ``role``, ``home_place_id``, ``last_seen_at`` e, se houver,
    ``alias``). Um participante com nome encontra o NPC pelo nome; sem nome, pelo identificador. Não grava nada."""
    npcs = list(npcs)
    registry = {name_key(n["name"]): n for n in npcs}
    by_alias = {n["alias"]: n for n in npcs if n.get("alias")}
    used_names = set(registry)
    aliases = set(by_alias)
    player_key = name_key(player_name) if player_name else None
    if player_key:
        used_names.add(player_key)
    cast: list[CastMember] = []
    in_cast: set[str] = set()

    def add(member: CastMember) -> None:
        cast.append(member)
        in_cast.add(name_key(member.name))

    def existing(p: Participant) -> Mapping[str, Any] | None:
        if p.name:
            return registry.get(name_key(p.name))
        # Sem nome: pelo identificador ou, nos NPCs antigos (o name guardava a descrição), pela frase.
        return by_alias.get(p.alias) or registry.get(name_key(p.descriptor))

    def taken_roles() -> list[str]:
        return [m.new.role for m in cast if m.new] + [registry[k].get("role") or "" for k in in_cast if k in registry]

    def new_alias(proposed: str, role: str) -> str:
        alias = unique_alias(proposed or normalize_alias(role), aliases)
        aliases.add(alias)
        return alias

    # 1. Participantes da proposta: primeiro os que já existem, depois os novos.
    cited: list[Participant] = []
    for p in participants_of(participants):
        if (p.name and name_key(p.name) == player_key) or p.key in {c.key for c in cited}:
            continue
        cited.append(p)
    for p in cited:
        npc = existing(p)
        if len(cast) < maximum and npc is not None and name_key(npc["name"]) not in in_cast:
            add(CastMember(name=npc["name"], npc_id=int(npc["id"]), from_participant=True,
                           alias=npc.get("alias") or "", descriptor=npc.get("descriptor") or "", participant=p.key))
    for p in cited:
        if len(cast) < maximum and existing(p) is None and (not p.name or name_key(p.name) not in in_cast):
            if p.name:
                role, gender = role_in_text(p.name), None
            else:  # o gênero que a frase deixa claro ("uma jovem pastora") decide o artigo do identificador
                role, gender = role_and_gender_in_text(p.descriptor)
                if role is None:
                    role, gender = role_and_gender_in_text(p.alias)
            ingredients = draw_npc(rng, used_names=used_names, place_type=place_type, taken_roles=taken_roles(),
                                   name=p.name or None, role=role, gender=gender)
            add(CastMember(name=ingredients.name, new=ingredients, from_participant=True,
                           alias=new_alias(p.alias, ingredients.role), descriptor=p.descriptor,
                           name_known=bool(p.name), participant=p.key))
    # 2. NPCs ligados ao lugar, o visto mais recentemente primeiro.
    if place_id:
        local = sorted((n for n in registry.values() if n.get("home_place_id") == place_id), key=_recent_first,
                       reverse=True)
        for npc in local:
            if len(cast) >= target:
                break
            if name_key(npc["name"]) not in in_cast:
                add(CastMember(name=npc["name"], npc_id=int(npc["id"]), alias=npc.get("alias") or "",
                               descriptor=npc.get("descriptor") or ""))
    # 3. NPCs novos sorteados, até o alvo (a personagem ainda não sabe o nome deles).
    while len(cast) < target:
        ingredients = draw_npc(rng, used_names=used_names, place_type=place_type, taken_roles=taken_roles())
        add(CastMember(name=ingredients.name, new=ingredients, alias=new_alias("", ingredients.role),
                       name_known=False))
    return cast


def uncast_labels(members: Iterable[CastMember], participants: Iterable[Any], player_name: str | None) -> list[str]:
    """Os participantes que ficaram fora do elenco (acima do máximo), como texto, para o Quadro inicial."""
    used = {m.participant for m in members if m.participant}
    player_key = name_key(player_name) if player_name else None
    return [p.label for p in participants_of(participants)
            if p.key not in used and not (p.name and name_key(p.name) == player_key)]


__all__ = [
    "ALIAS_FALLBACK",
    "ALIAS_MAX",
    "CAST_MAX",
    "CAST_TARGET",
    "CastMember",
    "Ingredients",
    "Participant",
    "article",
    "as_participant",
    "draw_npc",
    "draw_traits",
    "journey_seed",
    "looks_descriptive",
    "name_key",
    "normalize_alias",
    "participant_labels",
    "participants_json",
    "participants_of",
    "place_type_key",
    "base_role",
    "plan_cast",
    "role_for_gender",
    "role_and_gender_in_text",
    "role_in_text",
    "scene_rng",
    "uncast_labels",
    "unique_alias",
]
