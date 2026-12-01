"""Provedor falso do Narrador, para testes e para o esqueleto do MVP.

Não usa modelo algum: ``stream_chat`` devolve um texto fixo, palavra por palavra;
``complete`` devolve JSON válido para o esquema pedido (proposta da Cena inicial,
proposta de Cena do Aduran ou resumo de encerramento, ADR-076; preenchimento e
Melhorar texto), ou as respostas configuradas, em sequência.

Para simular o Aduran pedindo uma Cena, a resposta pode terminar com a marcação
``[[propor_cena]]`` (``propose=True`` a acrescenta numa linha própria). No serviço,
``HENDURAN_FAKE_PROPOSE=1`` liga a marcação (ver ``henduran/__main__.py``).
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import deque
from collections.abc import AsyncIterator, Callable, Iterable

from henduran.providers.base import ChatMessage, NarratorProvider

MARKER = "[[propor_cena]]"

DEFAULT_REPLY = (
    "O Narrador ouve com atenção. Esta é uma resposta de teste do provedor falso: "
    "nenhum modelo de linguagem está ativo ainda, mas o caminho entre a interface "
    "e o serviço local já funciona, palavra por palavra."
)

DEFAULT_SCENE_PROPOSAL = {
    "title": "Cena de teste",
    "motive": "Uma situação de teste do provedor falso começa no lugar inicial.",
    # Sem nome: a personagem não sabe o nome (o motor sorteia o nome real; rodada 3 dos NPCs).
    "participants": [{"name": "", "alias": "figura de teste", "descriptor": "Uma figura de teste, perto da porta."}],
}
DEFAULT_SCENE_SUMMARY = {"summary": "Resumo de teste do provedor falso: a Cena chegou ao fim."}
BOARD_SCHEMA_TITLE = "quadro_da_cena"  # henduran.narrative.board.SCHEMA_TITLE
BOARD_NO_CHANGE = {
    "place": "", "moment": "", "weather": "", "present": [], "left": [], "new_threads": [], "resolved_threads": [],
    "new_npcs": [], "npc_memories": [], "knowledge": [], "discoveries": [], "names_found": [],
}
NPC_SCHEMA_TITLE = "criador_de_npc"  # henduran.narrative.npc_maker.SCHEMA_TITLE
DEFAULT_PLACE_NAME = "Lugar de teste"


def default_aduran_proposal(messages: list[ChatMessage], number: int = 1) -> dict:
    """Proposta do Aduran com um lugar **novo** cujo nome ainda não aparece nas mensagens (nome único)."""
    seen = "\n".join(m.get("content", "") for m in messages)
    n = max(1, number)
    while re.search(rf"\b{re.escape(DEFAULT_PLACE_NAME)} {n}\b", seen):
        n += 1
    return {
        "title": f"Proposta de teste {n}",
        "place": {
            "kind": "novo",
            "name": f"{DEFAULT_PLACE_NAME} {n}",
            "type": "estrada",
            "description": "Um lugar inventado pelo provedor falso.",
        },
        "motive": "O personagem segue o plano que contou ao Aduran.",
        "participants": [],
    }


FILL_TEXT = "Sugestão de teste"
FILL_HISTORY = "<p>História de teste do provedor falso.</p>"


def fill_completion(json_schema: dict) -> dict:
    """Resposta válida para os esquemas do Narrador que preenche dados (``title`` ``preenchimento_*``).

    Textos: um texto de teste cortado no limite; Atributos e Perícias: os valores que faltam da
    distribuição do catálogo (``const`` = já escolhido), em ordem; História: um parágrafo.
    """
    from collections import Counter

    from henduran.rules import fatia1 as R

    title = json_schema.get("title")
    props = json_schema.get("properties", {})
    if title == "preenchimento_atributos":
        attrs = props["attributes"]["properties"]
        fixed = {k: v["const"] for k, v in attrs.items() if "const" in v}
        left = sorted((Counter(R.ATTRIBUTE_DISTRIBUTION) - Counter(fixed.values())).elements(), reverse=True)
        out = dict(fixed)
        for key in attrs:
            if key not in out:
                out[key] = left.pop(0)
        return {"attributes": out}
    if title == "preenchimento_pericias":
        prof = props["skill_profile"]
        profile = R.SKILL_PROFILES_BY_ID[prof.get("const") or prof["enum"][0]]
        skills = props["skills"]["properties"]
        fixed = {k: v["const"] for k, v in skills.items() if "const" in v}
        left = sorted((Counter(profile.counts) - Counter(fixed.values())).elements(), reverse=True)
        out = dict(fixed)
        for key in skills:
            if not left:
                break
            if key not in out:
                out[key] = left.pop(0)
        return {"skill_profile": profile.id, "skills": out}
    if title == "preenchimento_historia":
        return {"history": FILL_HISTORY}
    return {key: f"{FILL_TEXT} ({key})"[: spec.get("maxLength", 200)] for key, spec in props.items()}


def improve_completion(messages: list[ChatMessage]) -> str:
    """Melhorar texto: o texto do jogador com a primeira letra maiúscula e ponto final (marcas intactas)."""
    from henduran.narrative.improve import player_text

    text = player_text(messages).strip() or "Texto de teste."
    text = text[0].upper() + text[1:]
    return text if text[-1] in '.!?…"”*' else f"{text}."


def npc_completion(messages: list[ChatMessage]) -> dict:
    """Ficha válida do Criador de NPCs, com o nome e o papel sorteados (lidos do pedido)."""
    from henduran.narrative.npc_maker import LABEL_NPC, default_sheet

    user = next((m.get("content", "") for m in messages if LABEL_NPC in m.get("content", "")), "")
    user = user.split(LABEL_NPC, 1)[-1]
    name = re.search(r"^Nome: (.+)$", user, re.MULTILINE)
    role = re.search(r"^Papel: (.+)$", user, re.MULTILINE)
    return default_sheet(name.group(1).strip() if name else "Sem nome", role.group(1).strip() if role else "morador")


def default_completion(json_schema: dict | None, messages: list[ChatMessage] | None = None, number: int = 1) -> str:
    """JSON válido para os esquemas conhecidos (Cena inicial, proposta do Aduran, resumo ou preenchimento); sem esquema, um texto fixo."""
    if str((json_schema or {}).get("title", "")).startswith("preenchimento"):
        return json.dumps(fill_completion(json_schema or {}), ensure_ascii=False)
    if (json_schema or {}).get("title") == "melhorar_texto":
        return json.dumps({"text": improve_completion(messages or [])}, ensure_ascii=False)
    if (json_schema or {}).get("title") == BOARD_SCHEMA_TITLE:
        return json.dumps(BOARD_NO_CHANGE, ensure_ascii=False)
    if (json_schema or {}).get("title") == NPC_SCHEMA_TITLE:
        return json.dumps(npc_completion(messages or []), ensure_ascii=False)
    properties = (json_schema or {}).get("properties", {})
    if "summary" in properties:
        return json.dumps(DEFAULT_SCENE_SUMMARY, ensure_ascii=False)
    if "place" in properties:
        return json.dumps(default_aduran_proposal(messages or [], number), ensure_ascii=False)
    if "motive" in properties:
        return json.dumps(DEFAULT_SCENE_PROPOSAL, ensure_ascii=False)
    return DEFAULT_REPLY


class FakeNarratorProvider(NarratorProvider):
    """Emite ``reply`` palavra por palavra, com ``delay`` segundos entre palavras.

    ``propose``: acrescenta a marcação ``[[propor_cena]]`` numa linha própria no fim de ``reply``.
    ``completions``: respostas de ``complete``, consumidas em ordem (inclusive
    inválidas, para testar as novas tentativas); esgotadas, volta ao JSON padrão.
    ``stream_calls`` e ``complete_calls`` guardam as mensagens recebidas.

    O extrator do Quadro da Cena (esquema ``quadro_da_cena``, ADR-078) roda em segundo plano
    depois das respostas da Cena; para não disputar os roteiros acima, ele tem a fila e o
    registro próprios: ``board_completions`` (str, ou um chamável ``(mensagens) -> str``;
    esgotada, devolve uma atualização vazia, que não muda nada) e ``board_calls``. O Criador de
    NPCs (esquema ``criador_de_npc``, ADR-080) também: ``npc_completions`` (esgotada, uma ficha
    válida com o nome e o papel do pedido) e ``npc_calls``.
    """

    name = "fake"

    def __init__(
        self,
        reply: str = DEFAULT_REPLY,
        delay: float = 0.03,
        *,
        completions: Iterable[str] = (),
        propose: bool = False,
        board_completions: Iterable[str | Callable[[list[ChatMessage]], str]] = (),
        npc_completions: Iterable[str | Callable[[list[ChatMessage]], str]] = (),
    ) -> None:
        if delay < 0:
            raise ValueError("delay não pode ser negativo")
        self._reply = reply + ("\n" + MARKER if propose else "")
        self._delay = delay
        self.completions: deque[str] = deque(completions)
        self.stream_calls: list[list[ChatMessage]] = []
        self.complete_calls: list[tuple[list[ChatMessage], dict | None]] = []
        self.board_completions: deque[str | Callable[[list[ChatMessage]], str]] = deque(board_completions)
        self.board_calls: list[list[ChatMessage]] = []
        self.npc_completions: deque[str | Callable[[list[ChatMessage]], str]] = deque(npc_completions)
        self.npc_calls: list[list[ChatMessage]] = []
        self._proposals = 0

    @property
    def reply(self) -> str:
        return self._reply

    @reply.setter
    def reply(self, value: str) -> None:
        self._reply = value

    async def stream_chat(
        self,
        messages: list[ChatMessage],
        *,
        cancel: asyncio.Event | None = None,
    ) -> AsyncIterator[str]:
        self.stream_calls.append([dict(m) for m in messages])  # type: ignore[misc]
        words = self._reply.split(" ")
        for index, word in enumerate(words):
            if cancel is not None and cancel.is_set():
                return
            if self._delay > 0:
                if cancel is None:
                    await asyncio.sleep(self._delay)
                else:
                    try:
                        await asyncio.wait_for(cancel.wait(), timeout=self._delay)
                        return  # cancelado durante a espera
                    except TimeoutError:
                        pass
            else:
                await asyncio.sleep(0)
            if cancel is not None and cancel.is_set():
                return
            yield word if index == len(words) - 1 else word + " "

    async def complete(self, messages: list[ChatMessage], *, json_schema: dict | None = None) -> str:
        if (json_schema or {}).get("title") == BOARD_SCHEMA_TITLE:
            self.board_calls.append([dict(m) for m in messages])  # type: ignore[misc]
            await asyncio.sleep(0)
            if self.board_completions:
                item = self.board_completions.popleft()
                return item(messages) if callable(item) else item
            return default_completion(json_schema, messages)
        if (json_schema or {}).get("title") == NPC_SCHEMA_TITLE:
            self.npc_calls.append([dict(m) for m in messages])  # type: ignore[misc]
            await asyncio.sleep(0)
            if self.npc_completions:
                item = self.npc_completions.popleft()
                return item(messages) if callable(item) else item
            return default_completion(json_schema, messages)
        self.complete_calls.append(([dict(m) for m in messages], json_schema))  # type: ignore[misc]
        await asyncio.sleep(0)
        if self.completions:
            return self.completions.popleft()
        if "place" in (json_schema or {}).get("properties", {}):
            self._proposals += 1
        return default_completion(json_schema, messages, self._proposals)

    async def health(self) -> dict:
        return {"name": self.name, "ready": True}

    async def list_models(self) -> list[str]:
        return ["fake-narrator"]
