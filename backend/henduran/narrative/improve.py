"""Melhorar texto (``09-tela-da-jornada.md``, item 2.10; ``05-narrador-ia.md``, seção 6.2): pedido, prompt e validação.

Puro (sem provedor nem banco): :func:`prepare` confere o texto do campo de escrita e devolve o
:class:`~henduran.narrative.fill.FillPlan` com as mensagens, o esquema JSON fixo
(``{"text": "..."}``) e a função que valida a resposta. A execução (tempo limite, novas
tentativas e cancelamento) é a mesma do Narrador que preenche dados
(:func:`henduran.services.fill.run_fill`).

É uma chamada extra e pequena: **não grava mensagem, não entra no histórico nem no contexto
da Cena e não muda estado algum**. Quem aplica o texto melhorado no campo é a interface,
com Desfazer; ela nunca envia sozinha.

O motor confere o que dá para conferir sem entender o texto: as **falas** (``"fala"``) têm
de ser as mesmas em número (o modelo não pode criar nem apagar falas) e, se o jogador marcou
**ações** (``*ação*``), o texto melhorado também as marca. Resposta fora disso volta ao modelo
com o motivo, como nas outras propostas.
"""

from __future__ import annotations

import re
from typing import Any

from henduran.narrative.fill import FillInvalid, FillPlan, _load, _object_schema
from henduran.narrative.scene import InvalidProposal
from henduran.providers.base import ChatMessage
from henduran.rules.creation import FieldError, check_text
from henduran.services.narration import PLAYER_MESSAGE_MAX

REQUEST_FIELDS = ("text",)
KIND = "improve"
SCHEMA_TITLE = "melhorar_texto"
TEXT_START = "<<<"  # delimitadores do texto do jogador na mensagem ao modelo
TEXT_END = ">>>"

# Marcas do chat (as mesmas da interface, ``app/src/screens/journey/messageMarkup.ts``).
# Pares tomados da esquerda para a direita; par vazio ou só com espaços não é marca.
_SPEECH = re.compile(r'"([^"]*)"|“([^”]*)”')
_ACTION = re.compile(r"\*{1,2}([^*]*)\*{1,2}")
_PARAGRAPH = re.compile(r"\n{2,}")

SYSTEM = (
    "Você revisa o texto que o jogador escreveu no chat do Henduran, um RPG solo, antes de ele enviar. Você só "
    "melhora a redação: o jogador confere e decide.\n"
    "- Escreva em português do Brasil.\n"
    "- Corrija ortografia, pontuação e concordância e deixe as frases mais claras e fluidas.\n"
    "- Não mude o que o personagem faz nem o que ele diz: mantenha cada ação, cada fala e a ordem delas. Não "
    "acrescente ações, falas, pensamentos, sentimentos, detalhes ou fatos que o jogador não escreveu, e não "
    "resolva o resultado do que o personagem tenta.\n"
    '- Marcas do chat: fala entre aspas ("assim") e ação entre asteriscos (*assim*); o resto é narração. '
    "Mantenha as marcas que o jogador usou e o mesmo número de falas entre aspas; não crie falas novas.\n"
    "- Nas falas, preserve as palavras, as gírias e o jeito de falar do personagem; corrija só erros evidentes "
    "de digitação.\n"
    "- Mantenha a pessoa gramatical (eu, ele, você) e o tamanho aproximado do texto.\n"
    '- Responda somente com o objeto JSON {"text": "..."}, sem comentários nem texto fora dele.'
)


def _paragraphs(text: str) -> list[str]:
    return [p for p in _PARAGRAPH.split(text) if p.strip()]


def _marked(pattern: re.Pattern[str], text: str) -> int:
    return sum(1 for m in pattern.finditer(text) if "".join(g or "" for g in m.groups()).strip())


def speech_count(text: str) -> int:
    """Quantas falas marcadas (``"..."`` ou ``“...”``) o texto tem, parágrafo a parágrafo."""
    return sum(_marked(_SPEECH, p) for p in _paragraphs(text))


def action_count(text: str) -> int:
    """Quantas ações marcadas (``*...*``) o texto tem, fora das falas."""
    return sum(_marked(_ACTION, _SPEECH.sub("", p)) for p in _paragraphs(text))


def prepare(body: dict[str, Any]) -> FillPlan:
    """Confere o pedido (``{"text"}``) e monta o plano. Levanta :class:`FillInvalid` (422)."""
    errors: list[FieldError] = []
    text = check_text(errors, "text", body.get("text"), PLAYER_MESSAGE_MAX, "O texto")
    if text is None:
        raise FillInvalid("texto_invalido", errors[0].message, errors)
    speeches = speech_count(text)
    actions = action_count(text)

    user = (
        f"Melhore a redação do texto abaixo, entre {TEXT_START} e {TEXT_END}. Ele tem {speeches} "
        f"{'fala marcada' if speeches == 1 else 'falas marcadas'} entre aspas; o texto melhorado deve ter o mesmo "
        f"número.\n\n{TEXT_START}\n{text}\n{TEXT_END}"
    )
    messages: list[ChatMessage] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    schema = {
        "title": SCHEMA_TITLE,
        **_object_schema({"text": {"type": "string", "minLength": 1, "maxLength": PLAYER_MESSAGE_MAX}}),
    }

    def parse(raw: str) -> dict[str, Any]:
        data = _load(raw, ("text",))
        problems: list[FieldError] = []
        improved = check_text(problems, "text", data["text"], PLAYER_MESSAGE_MAX, "'text'")
        if improved is None:
            raise InvalidProposal(problems[0].message)
        got = speech_count(improved)
        if got != speeches:
            raise InvalidProposal(
                f"O texto do jogador tem {speeches} fala(s) entre aspas e o melhorado tem {got}; "
                "mantenha as mesmas falas, sem criar nem apagar nenhuma."
            )
        if actions and not action_count(improved):
            raise InvalidProposal("O jogador marcou ações entre asteriscos (*assim*); mantenha essas marcas.")
        return {"text": improved}

    return FillPlan(kind=KIND, messages=messages, schema=schema, parse=parse)


def player_text(messages: list[ChatMessage]) -> str:
    """O texto do jogador na primeira mensagem do usuário (para o provedor falso devolver)."""
    for m in messages:
        if m.get("role") == "user":
            content = m.get("content", "")
            start = content.find(f"{TEXT_START}\n")
            end = content.rfind(f"\n{TEXT_END}")
            if start >= 0 and end > start:
                return content[start + len(TEXT_START) + 1:end]
    return ""


__all__ = [
    "KIND",
    "REQUEST_FIELDS",
    "SCHEMA_TITLE",
    "SYSTEM",
    "action_count",
    "player_text",
    "prepare",
    "speech_count",
]
