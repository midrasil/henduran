"""Agente Criador de NPCs (ADR-080, item 5): pedido, prompt e validação.

Puro (sem provedor nem banco), no molde de :mod:`henduran.narrative.board`: :func:`prepare` recebe
os ingredientes sorteados pelo motor (:mod:`henduran.narrative.cast`), o Mundo resumido, o lugar e
o motivo da Cena, e devolve o :class:`~henduran.narrative.fill.FillPlan`. A execução (tempo limite,
no máximo uma nova tentativa, cancelamento e medição) e a gravação ficam em
:mod:`henduran.services.npcs`.

**A IA propõe, o motor valida.** A saída é só a parte narrativa da ficha (ADR-078, item 6):
aparência, voz, fala de exemplo, trejeitos, o que nunca faria, quer, teme e um segredo. O motor
confere:

- tamanhos máximos e campos não vazios;
- o **nome** é o sorteado (o agente não o troca);
- o **papel** é o sorteado, no máximo ajustado ao gênero ("curandeira" → "curandeiro"): mesmas
  palavras, cada uma com as mesmas três primeiras letras;
- **nenhum número de regra** (vida, vontade, dano, atributos, perícias, níveis, bônus).

Instruções fixas primeiro (iguais em toda chamada, para o ``llama-server`` reaproveitar o cache do
prefixo) e dados variáveis no fim (ADR-080, item 4). O idioma das instruções segue o do extrator do
Quadro (português; ADR-079 em aberto).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from henduran.narrative.fill import FillPlan, _load, _object_schema
from henduran.narrative.scene import InvalidProposal
from henduran.providers.base import ChatMessage

KIND = "npc"
SCHEMA_TITLE = "criador_de_npc"
RETRIES = 1  # agente de segundo plano: no máximo uma nova tentativa (ADR-080, item 4)
ROLE_MAX = 60
OUTPUT_LIMITS: dict[str, int] = {
    "appearance": 240,
    "voice": 160,
    "sample_line": 160,
    "mannerisms": 120,
    "never_would": 120,
    "wants": 120,
    "fears": 120,
    "secret": 200,
}
SHEET_KEYS = tuple(OUTPUT_LIMITS)
FIELDS = ("name", "role", *SHEET_KEYS)
MOTIVE_MAX = 300
PLACE_TEXT_MAX = 400

# ------------------------------------------------------------------ textos (ADR-079: idioma em aberto)
SYSTEM = (
    "Você escreve a ficha narrativa de um personagem não jogador (NPC) de um RPG solo de fantasia. O jogo já "
    "sorteou o nome, o papel, o gênero, a idade, dois traços de personalidade e a atitude inicial; você dá forma a "
    "esses ingredientes, sem trocá-los. Responda em JSON.\n"
    "- Escreva em português do Brasil, com frases curtas e concretas, coerentes com o Mundo, o lugar e o motivo "
    "da Cena.\n"
    '- "name": exatamente o nome sorteado. "role": o papel sorteado; só ajuste a palavra ao gênero sorteado, se '
    "precisar (curandeira ou curandeiro).\n"
    '- "appearance": como os outros o veem. "voice": o jeito de falar. "sample_line": uma fala típica dele, em '
    'primeira pessoa. "mannerisms": um ou dois trejeitos. "never_would": algo que ele nunca faria. "wants" e '
    '"fears": o que quer e o que teme. "secret": um segredo que ele esconde.\n'
    "- Os itens de ponto de partida (quer, teme, trejeito) são sugestões: use-os ou troque por algo melhor.\n"
    "- Nada de números de regra (vida, vontade, dano, atributos, perícias, níveis, bônus) nem de poderes.\n"
    "- Responda somente com o objeto JSON pedido, sem comentários nem texto fora dele."
)
LABEL_WORLD = "Mundo:"
LABEL_PLACE = "Lugar da Cena:"
LABEL_MOTIVE = "Motivo da Cena:"
LABEL_NPC = "Ingredientes sorteados:"
LABEL_REQUEST = "Escreva a ficha deste NPC."

_RULE_NUMBERS = re.compile(
    r"(?<!\w)[+-]\d"
    r"|\d+\s*(?:pontos?|pv|xp|de\s+(?:vida|vontade|dano))(?!\w)"
    r"|(?<!\w)(?:vida|vontade|dano|patamar|atributos?|per[ií]cias?|n[ií]vel|for[çc]a|vigor)\s*[:=]?\s*\d",
    re.IGNORECASE,
)


def schema() -> dict[str, Any]:
    return {
        "title": SCHEMA_TITLE,
        **_object_schema({
            "name": {"type": "string", "minLength": 1, "maxLength": 80},
            "role": {"type": "string", "minLength": 1, "maxLength": ROLE_MAX},
            **{k: {"type": "string", "minLength": 1, "maxLength": m} for k, m in OUTPUT_LIMITS.items()},
        }),
    }


def world_short(world: Mapping[str, Any] | None) -> str:
    """O Mundo resumido para os agentes: nome, época, tom e religiões (sem a lista de lugares)."""
    if not world:
        return "(indisponível)"
    era = world.get("era") or {}
    tone = world.get("tone") or {}
    lines = [
        f"Nome: {world.get('name', '')}",
        f"Época: {era.get('name', '')}. {era.get('description', '')}".strip(),
        f"Tom: {tone.get('name', '')}. {tone.get('description', '')}".strip(),
    ]
    religions = [r.get("name", "") for r in world.get("religions") or [] if isinstance(r, dict)]
    if religions:
        lines.append("Religiões: " + ", ".join(religions))
    return "\n".join(lines)


def _clean(value: Any, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise InvalidProposal(f"'{field}' deve ser texto.")
    text = " ".join(value.split())
    if not text:
        raise InvalidProposal(f"'{field}' não pode ser vazio.")
    if len(text) > maximum:
        raise InvalidProposal(f"'{field}' passa de {maximum} caracteres.")
    if "\x00" in text:
        raise InvalidProposal(f"'{field}' tem caracteres inválidos.")
    if _RULE_NUMBERS.search(text):
        raise InvalidProposal(f"'{field}' tem números de regra; descreva só a pessoa, sem valores de jogo.")
    return text


def same_role(drawn: str, proposed: str) -> bool:
    """O papel proposto é o sorteado, no máximo ajustado ao gênero (mesmas palavras e prefixos)."""
    a, b = drawn.casefold().split(), proposed.casefold().split()
    return len(a) == len(b) and all(x[:3] == y[:3] for x, y in zip(a, b, strict=True))


def prepare(
    *,
    npc: Mapping[str, Any],
    world: Mapping[str, Any] | None,
    place: Mapping[str, Any] | None,
    motive: str | None,
) -> FillPlan:
    """Pedido ao Criador para o NPC ``npc`` (``name``, ``role``, ``gender``, ``age``, ``traits``,
    ``attitude`` e a reserva ``wants``, ``fears``, ``mannerisms``)."""
    name = str(npc["name"])
    role = str(npc["role"])
    traits = ", ".join(npc.get("traits") or []) or "(nenhum)"
    ingredients = "\n".join([
        f"Nome: {name}",
        f"Papel: {role}",
        f"Gênero: {npc.get('gender', '')}",
        f"Idade: {npc.get('age', '')}",
        f"Traços: {traits}",
        f"Atitude inicial com o personagem do jogador: {npc.get('attitude', '')}",
        "Ponto de partida (pode trocar): "
        f"quer {npc.get('wants') or '-'}; teme {npc.get('fears') or '-'}; trejeito: {npc.get('mannerisms') or '-'}",
    ])
    if place:
        place_text = f"{place.get('name', '')} ({place.get('type', '')}). {place.get('description', '') or ''}".strip()
    else:
        place_text = "(não informado)"
    user = "\n\n".join([
        f"{LABEL_WORLD}\n{world_short(world)}",
        f"{LABEL_PLACE}\n{place_text[:PLACE_TEXT_MAX]}",
        f"{LABEL_MOTIVE}\n{(motive or '(não informado)')[:MOTIVE_MAX]}",
        f"{LABEL_NPC}\n{ingredients}",
        LABEL_REQUEST,
    ])
    messages: list[ChatMessage] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]

    def parse(raw: str) -> dict[str, str]:
        data = _load(raw, FIELDS)
        got_name = data["name"]
        if not isinstance(got_name, str) or " ".join(got_name.split()).casefold() != " ".join(name.split()).casefold():
            raise InvalidProposal(f"'name' deve ser exatamente '{name}'; não troque o nome.")
        got_role = _clean(data["role"], "role", ROLE_MAX)
        if not same_role(role, got_role):
            raise InvalidProposal(f"'role' deve ser '{role}' (só ajuste a palavra ao gênero, se precisar).")
        out = {"role": got_role}
        for key, maximum in OUTPUT_LIMITS.items():
            out[key] = _clean(data[key], key, maximum)
        return out

    return FillPlan(kind=KIND, messages=messages, schema=schema(), parse=parse)


def default_sheet(name: str, role: str) -> dict[str, str]:
    """Uma ficha válida (o provedor falso a devolve por padrão)."""
    return {
        "name": name,
        "role": role,
        "appearance": "Roupas gastas e olhar atento.",
        "voice": "Fala devagar, escolhendo as palavras.",
        "sample_line": "Já vi muita gente passar por aqui.",
        "mannerisms": "Esfrega as mãos quando pensa.",
        "never_would": "Trair quem o ajudou.",
        "wants": "Juntar o bastante para a velhice.",
        "fears": "Perder o pouco que tem.",
        "secret": "Guarda uma carta que nunca abriu.",
    }


__all__ = [
    "FIELDS",
    "KIND",
    "OUTPUT_LIMITS",
    "RETRIES",
    "SCHEMA_TITLE",
    "SYSTEM",
    "default_sheet",
    "prepare",
    "same_role",
    "schema",
    "world_short",
]
