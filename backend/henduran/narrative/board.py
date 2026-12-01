"""Extrator do Quadro da Cena (ADR-078, itens 2 e 3; fatia 1): pedido, prompt e validação.

Puro (sem provedor nem banco), no molde de :mod:`henduran.narrative.improve`: :func:`prepare`
recebe o Quadro atual, a última mensagem do jogador e a resposta do Narrador e devolve o
:class:`~henduran.narrative.fill.FillPlan` com as mensagens, o esquema JSON fixo e a função
que valida a resposta. A execução (tempo limite, novas tentativas e cancelamento) é a mesma
do Narrador que preenche dados (:func:`henduran.services.fill.run_fill`); quem grava é
:mod:`henduran.services.scene_board`.

**A IA propõe, o motor valida e aplica.** O resultado de ``parse`` é o Quadro **novo**
inteiro (o atual com as mudanças aplicadas), e o motor confere:

- tamanhos máximos de cada campo e da lista de presentes e de fios;
- **nomes**: só entra quem já está no Quadro, o personagem do jogador, um participante da
  Cena ou um nome que aparece no texto da resposta do Narrador (o modelo não inventa gente);
- **correções do jogador**: uma linha com ``corrected`` nunca é alterada nem removida, e um
  fio corrigido nunca é resolvido pelo extrator (a proposta sobre ela é ignorada, sem erro);
- fios resolvidos têm de ser números de fios em aberto do Quadro.

**Registros da Cena** (ADR-080, item 4: na mesma chamada, para não somar outra chamada por turno),
no máximo :data:`RECORDS_MAX` de cada por resposta, devolvidos em ``records``:

- ``new_npcs``: NPCs improvisados pelo Narrador (nome, papel e, opcional, o gênero quando o texto o
  deixa claro: ``mulher``, ``homem`` ou vazio), com a mesma regra de nomes; quem já está registrado é
  ignorado (a ficha dele nunca é sobrescrita). O motor sorteia o resto (o gênero só se vier vazio); a
  ficha fica a da reserva por tabela até a troca de Cena, quando o Criador de NPCs a escreve
  (:mod:`henduran.services.npcs`).
- ``npc_memories``: o que um NPC registrado (ou um dos ``new_npcs`` desta resposta) passou a saber ou
  lembrar, com a confiança (``viu``, ``ouviu dizer`` ou ``suspeita``). O personagem do jogador não é NPC.
- ``knowledge``: o que a **personagem do jogador** descobriu ("O que sei"), por assunto, com a origem
  (``viu``, ``ouviu dizer`` ou ``suspeita``) e as pessoas a que o fato se refere (``people``: vínculo
  registro–NPC). O motor só mantém em ``people`` os NPCs registrados (pelo nome ou pelo identificador);
  o resto é descartado, sem recusar a resposta.
- ``discoveries``: os blocos da ficha de um NPC (``personalidade``, ``motivacoes`` ou ``segredo``) que a
  resposta mostrou claramente à personagem (descoberta por blocos, decisão de 2026-11-30). O NPC tem de
  ser registrado (ou um dos ``new_npcs`` desta resposta); bloco já descoberto é ignorado pelo motor.
- ``names_found``: a personagem descobriu o nome de um NPC que ela só conhecia pelo identificador (a
  pessoa se apresentou, alguém disse o nome ou ela o leu), com ``how``. O motor só aceita NPCs cujo nome
  ainda não foi descoberto e cujo nome aparece no texto da resposta do Narrador; o resto é descartado.

**Identificadores**: o Quadro guarda os NPCs pelo nome real; quando o extrator usa o identificador de um
NPC (ex.: "jovem pastora"), o motor o troca pelo nome antes de validar, para não criar gente repetida.

O extrator só **acrescenta** registros: memórias e fatos repetidos não entram de novo, e o que o
jogador corrigiu nunca é alterado.

Resposta fora disso volta ao modelo com o motivo, como nas outras propostas
(:class:`~henduran.narrative.scene.InvalidProposal`). Texto vazio num campo mantém o valor
anterior. O Quadro tem procedência "narrada" e não leva números de regra.

Os textos do prompt ficam em constantes isoladas (:data:`SYSTEM` e os rótulos): o idioma das
instruções internas ainda está em aberto (ADR-079).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from henduran.narrative.fill import FillPlan, _load, _object_schema
from henduran.narrative.scene import InvalidProposal
from henduran.providers.base import ChatMessage
from henduran.storage.npcs import BLOCK_NAMES, CONFIDENCES, KNOWLEDGE_MAX, MEMORY_MAX, NAME_HOWS, ROLE_MAX, SUBJECT_MAX
from henduran.storage.npcs import NAME_MAX as NPC_NAME_MAX
from henduran.storage.scene_board import (
    HOLDING_MAX,
    MOMENT_MAX,
    MOOD_MAX,
    NAME_MAX,
    PLACE_MAX,
    POSITION_MAX,
    POSTURE_MAX,
    STATE_FIELDS,
    THREAD_MAX,
    THREAD_OPEN,
    THREAD_RESOLVED,
    WEATHER_MAX,
    name_key,
)

KIND = "board"
SCHEMA_TITLE = "quadro_da_cena"
PRESENT_MAX = 12  # pessoas no Quadro
OPEN_THREADS_MAX = 8  # fios em aberto no Quadro
NEW_THREADS_MAX = 3  # fios novos por atualização
PLAYER_TEXT_MAX = 4000  # a mensagem do jogador no pedido
REPLY_TEXT_MAX = 8000  # a resposta do Narrador no pedido (o fim dela, se for maior)
TEXT_START = "<<<"
TEXT_END = ">>>"
RECORDS_MAX = 3  # NPCs novos, memórias e fatos por resposta (cada um)
FIELDS = ("place", "moment", "weather", "present", "left", "new_threads", "resolved_threads", "new_npcs",
          "npc_memories", "knowledge", "discoveries", "names_found")
NEW_NPC_FIELDS = ("name", "role")
NEW_NPC_OPTIONAL = ("gender",)
GENDERS = ("mulher", "homem")
MEMORY_FIELDS = ("npc", "text", "confidence")
KNOWLEDGE_FIELDS = ("subject", "text", "origin")
KNOWLEDGE_OPTIONAL = ("people",)
PEOPLE_MAX = 3  # pessoas ligadas a um registro do "O que sei"
DISCOVERY_FIELDS = ("name", "block")
NAME_FOUND_FIELDS = ("npc", "how")
PERSON_FIELDS = ("name", *STATE_FIELDS)
_LIMITS = {"posture": POSTURE_MAX, "position": POSITION_MAX, "holding": HOLDING_MAX, "mood": MOOD_MAX}

# ------------------------------------------------------------------ textos (ADR-079: idioma em aberto)
SYSTEM = (
    "Você mantém o Quadro da Cena de um RPG solo: uma ficha curta do estado narrativo atual da Cena (onde, "
    "quando, quem está presente e como está, e o que ficou em aberto). Leia o Quadro atual, a última mensagem do "
    "jogador e a resposta do Narrador, e devolva só o que mudou, em JSON.\n"
    "- Escreva em português do Brasil, com textos curtos.\n"
    "- Use só o que está escrito na resposta do Narrador e no Quadro. Não invente pessoas, objetos nem fatos; "
    "não resolva o que ainda não aconteceu.\n"
    '- "present": cada pessoa cujo estado aparece ou muda na resposta, com "name" (o nome como está no Quadro ou '
    'no texto), "posture" (de pé, sentado, deitado...), "position" (onde está), "holding" (o que segura) e "mood" '
    "(o humor). Texto vazio mantém o valor anterior; quem não mudou pode ficar de fora.\n"
    '- "left": os nomes de quem saiu da Cena.\n'
    '- "new_threads": perguntas ou pendências novas que ficaram em aberto (até 3, curtas).\n'
    '- "resolved_threads": os números dos fios em aberto que a resposta resolveu.\n'
    '- "place", "moment" e "weather": onde exatamente a Cena está agora, o momento (dentro do período do dia '
    "informado; o período só muda pelo jogo) e o clima ou a atmosfera. Texto vazio mantém o valor anterior.\n"
    '- "new_npcs": pessoas novas que o Narrador apresentou pelo nome e que não estão entre os NPCs registrados, '
    'com "name", "role" (o papel ou a ocupação, curto) e "gender" ("mulher" ou "homem" se o texto deixar '
    'claro; senão ""). Até 3.\n'
    '- "npc_memories": o que um NPC registrado (ou um de "new_npcs") ficou sabendo ou passou a lembrar nesta '
    'resposta, com "npc" (o nome), "text" (curto) e "confidence" ("viu", "ouviu dizer" ou "suspeita"). Até 3.\n'
    '- "knowledge": o que a personagem do jogador descobriu nesta resposta, com "subject" (o assunto, curto), '
    '"text" (o fato, curto), "origin" ("viu", "ouviu dizer" ou "suspeita") e "people" (os nomes dos NPCs '
    'registrados de quem o fato fala; pode ser vazia). Até 3. Só o que é novo e importante.\n'
    '- "discoveries": só quando a resposta do Narrador mostra claramente à personagem um aspecto de um NPC '
    'registrado: "name" (o nome) e "block": "personalidade" (o jeito de ser, de falar, os traços), "motivacoes" '
    '(o que ele quer ou teme) ou "segredo" (o segredo dele). Na dúvida, não marque. Até 3.\n'
    '- "names_found": só quando a resposta do Narrador mostra à personagem o nome de alguém da lista "Nomes '
    'que a personagem ainda não sabe": "npc" (o nome) e "how": "se apresentou" (a pessoa disse o próprio '
    'nome), "alguém disse" (outra pessoa o disse) ou "leu" (a personagem o leu). O Narrador usar o nome na '
    'narração não basta. Na dúvida, não marque. Até 3.\n'
    "- Nada de números de regra (vida, vontade, dano) nem de testes.\n"
    "- Responda somente com o objeto JSON pedido, sem comentários nem texto fora dele."
)
LABEL_BOARD = "Quadro atual:"
LABEL_NPCS = "NPCs registrados presentes:"
LABEL_UNKNOWN_NAMES = "Nomes que a personagem ainda não sabe (nome: como ela chama a pessoa):"
LABEL_PLAYER = "Última mensagem do jogador:"
LABEL_REPLY = "Resposta do Narrador:"
LABEL_NO_PLAYER = "(nenhuma)"
LABEL_REQUEST = "Atualize o Quadro com o que a resposta do Narrador estabeleceu."


# ------------------------------------------------------------------ esquema
def _text(maximum: int) -> dict[str, Any]:
    return {"type": "string", "maxLength": maximum}


def schema() -> dict[str, Any]:
    person = _object_schema({
        "name": {"type": "string", "minLength": 1, "maxLength": NAME_MAX},
        **{f: _text(_LIMITS[f]) for f in STATE_FIELDS},
    })
    return {
        "title": SCHEMA_TITLE,
        **_object_schema({
            "place": _text(PLACE_MAX),
            "moment": _text(MOMENT_MAX),
            "weather": _text(WEATHER_MAX),
            "present": {"type": "array", "maxItems": PRESENT_MAX, "items": person},
            "left": {"type": "array", "maxItems": PRESENT_MAX,
                     "items": {"type": "string", "minLength": 1, "maxLength": NAME_MAX}},
            "new_threads": {"type": "array", "maxItems": NEW_THREADS_MAX,
                            "items": {"type": "string", "minLength": 1, "maxLength": THREAD_MAX}},
            "resolved_threads": {"type": "array", "maxItems": OPEN_THREADS_MAX, "items": {"type": "integer"}},
            "new_npcs": {"type": "array", "maxItems": RECORDS_MAX, "items": _object_schema({
                "name": {"type": "string", "minLength": 1, "maxLength": NPC_NAME_MAX},
                "role": {"type": "string", "minLength": 1, "maxLength": ROLE_MAX},
                "gender": {"type": "string", "enum": [*GENDERS, ""]},
            }, required=list(NEW_NPC_FIELDS))},
            "npc_memories": {"type": "array", "maxItems": RECORDS_MAX, "items": _object_schema({
                "npc": {"type": "string", "minLength": 1, "maxLength": NPC_NAME_MAX},
                "text": {"type": "string", "minLength": 1, "maxLength": MEMORY_MAX},
                "confidence": {"type": "string", "enum": list(CONFIDENCES)},
            })},
            "knowledge": {"type": "array", "maxItems": RECORDS_MAX, "items": _object_schema({
                "subject": {"type": "string", "minLength": 1, "maxLength": SUBJECT_MAX},
                "text": {"type": "string", "minLength": 1, "maxLength": KNOWLEDGE_MAX},
                "origin": {"type": "string", "enum": list(CONFIDENCES)},
                "people": {"type": "array", "maxItems": PEOPLE_MAX,
                           "items": {"type": "string", "minLength": 1, "maxLength": NPC_NAME_MAX}},
            })},
            "discoveries": {"type": "array", "maxItems": RECORDS_MAX, "items": _object_schema({
                "name": {"type": "string", "minLength": 1, "maxLength": NPC_NAME_MAX},
                "block": {"type": "string", "enum": list(BLOCK_NAMES)},
            })},
            "names_found": {"type": "array", "maxItems": RECORDS_MAX, "items": _object_schema({
                "npc": {"type": "string", "minLength": 1, "maxLength": NPC_NAME_MAX},
                "how": {"type": "string", "enum": list(NAME_HOWS)},
            })},
        }),
    }


# ------------------------------------------------------------------ texto do Quadro para o extrator
def board_text(board: dict[str, Any]) -> str:
    """O Quadro como o extrator o lê: com os números dos fios em aberto."""
    lines = []
    for label, key in (("Lugar", "place"), ("Momento", "moment"), ("Clima", "weather")):
        lines.append(f"{label}: {board.get(key) or '(não informado)'}")
    lines.append("Presentes:")
    for p in board["present"]:
        who = f"{p['name']} (personagem do jogador)" if p["is_player"] else p["name"]
        lines.append(f"- {who}: " + "; ".join(f"{f}: {p[f] or '-'}" for f in STATE_FIELDS))
    open_threads = [t for t in board["threads"] if t["status"] == THREAD_OPEN]
    lines.append("Fios em aberto:")
    lines += [f"- [{t['id']}] {t['text']}" for t in open_threads] or ["(nenhum)"]
    return "\n".join(lines)


# ------------------------------------------------------------------ validação
def _mentioned(key: str, text_key: str) -> bool:
    """Se o nome (já normalizado) aparece como palavra inteira no texto (já normalizado)."""
    return re.search(rf"(?<!\w){re.escape(key)}(?!\w)", text_key) is not None


def _line(value: Any, field: str, maximum: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise InvalidProposal(f"'{field}' deve ser texto.")
    text = " ".join(value.split())
    if required and not text:
        raise InvalidProposal(f"'{field}' não pode ser vazio.")
    if len(text) > maximum:
        raise InvalidProposal(f"'{field}' passa de {maximum} caracteres.")
    if "\x00" in text:
        raise InvalidProposal(f"'{field}' tem caracteres inválidos.")
    return text


def _list(value: Any, field: str, maximum: int) -> list[Any]:
    if not isinstance(value, list):
        raise InvalidProposal(f"'{field}' deve ser uma lista.")
    if len(value) > maximum:
        raise InvalidProposal(f"'{field}' tem mais de {maximum} itens.")
    return value


def prepare(
    *,
    board: dict[str, Any],
    player_text: str | None,
    reply_text: str,
    player_name: str | None,
    participants: Iterable[str] = (),
    npc_names: Iterable[str] = (),
    aliases: Mapping[str, str] | None = None,
    unknown_names: Mapping[str, str] | None = None,
) -> FillPlan:
    """Monta o pedido ao extrator e a validação da resposta sobre ``board`` (o Quadro atual).

    ``npc_names``: os nomes de todos os NPCs registrados na Jornada. ``aliases``: identificador → nome
    de cada NPC. ``unknown_names``: nome → identificador dos NPCs cujo nome a personagem ainda não sabe.
    ``participants``: os participantes da Cena como texto (nome ou identificador).
    """
    reply_text = reply_text or ""
    participants = [p for p in participants if isinstance(p, str)]
    alias_names = {name_key(a): n for a, n in (aliases or {}).items() if a and n}
    unknown = {name_key(n): a for n, a in (unknown_names or {}).items() if n}
    allowed = {name_key(p["name"]) for p in board["present"]}
    allowed |= {name_key(p) for p in participants if p.strip() and name_key(p) not in alias_names}
    if player_name:
        allowed.add(name_key(player_name))
    reply_key = name_key(reply_text)
    registered = {name_key(n): n for n in npc_names if isinstance(n, str) and n.strip()}
    player_key = name_key(player_name) if player_name else None

    def real(name: str) -> str:
        """O nome real quando o extrator usou o identificador de um NPC (que não é também um nome)."""
        key = name_key(name)
        return alias_names[key] if key not in registered and key in alias_names else name

    present_npcs = [registered[name_key(p["name"])] for p in board["present"] if name_key(p["name"]) in registered]
    open_ids = {int(t["id"]) for t in board["threads"] if t["status"] == THREAD_OPEN and t.get("id") is not None}

    known = sorted({p["name"] for p in board["present"]} | set(participants) | ({player_name} if player_name else set()))
    shown_reply = reply_text[-REPLY_TEXT_MAX:]
    shown_player = (player_text or "").strip()[:PLAYER_TEXT_MAX] or LABEL_NO_PLAYER
    user = "\n\n".join([
        f"{LABEL_BOARD}\n{board_text(board)}",
        "Nomes conhecidos: " + (", ".join(known) if known else "(nenhum)"),
        f"{LABEL_NPCS} " + (", ".join(present_npcs) if present_npcs else "(nenhum)"),
        f"{LABEL_UNKNOWN_NAMES} " + (", ".join(f"{registered.get(k, k)}: {a}" for k, a in unknown.items())
                                     if unknown else "(nenhum)"),
        f"{LABEL_PLAYER}\n{TEXT_START}\n{shown_player}\n{TEXT_END}",
        f"{LABEL_REPLY}\n{TEXT_START}\n{shown_reply}\n{TEXT_END}",
        LABEL_REQUEST,
    ])
    messages: list[ChatMessage] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]

    def parse(raw: str) -> dict[str, Any]:
        data = _load(raw, FIELDS)
        scene = {
            "place": _line(data["place"], "place", PLACE_MAX),
            "moment": _line(data["moment"], "moment", MOMENT_MAX),
            "weather": _line(data["weather"], "weather", WEATHER_MAX),
        }
        updates: list[dict[str, str]] = []
        seen: set[str] = set()
        for i, item in enumerate(_list(data["present"], "present", PRESENT_MAX)):
            if not isinstance(item, dict):
                raise InvalidProposal(f"'present[{i}]' deve ser um objeto.")
            missing = [k for k in PERSON_FIELDS if k not in item]
            extra = [str(k)[:40] for k in item if k not in PERSON_FIELDS]
            if missing or extra:
                raise InvalidProposal(
                    f"'present[{i}]' deve ter exatamente as chaves {', '.join(PERSON_FIELDS)}."
                )
            name = real(_line(item["name"], f"present[{i}].name", NAME_MAX, required=True))
            key = name_key(name)
            if key in seen:
                raise InvalidProposal(f"'{name}' aparece duas vezes em 'present'.")
            seen.add(key)
            if key not in allowed and not _mentioned(key, reply_key):
                raise InvalidProposal(
                    f"'{name}' não está no Quadro, entre os nomes conhecidos nem no texto da resposta do Narrador; "
                    "não invente pessoas."
                )
            person = {"name": name}
            for f in STATE_FIELDS:
                person[f] = _line(item[f], f"present[{i}].{f}", _LIMITS[f])
            updates.append(person)
        left: set[str] = set()
        for i, name in enumerate(_list(data["left"], "left", PRESENT_MAX)):
            key = name_key(real(_line(name, f"left[{i}]", NAME_MAX, required=True)))
            if key in seen:
                raise InvalidProposal(f"'{name}' não pode estar em 'present' e em 'left' ao mesmo tempo.")
            left.add(key)
        new_threads = [
            _line(t, f"new_threads[{i}]", THREAD_MAX, required=True)
            for i, t in enumerate(_list(data["new_threads"], "new_threads", NEW_THREADS_MAX))
        ]
        resolved: set[int] = set()
        for i, value in enumerate(_list(data["resolved_threads"], "resolved_threads", OPEN_THREADS_MAX)):
            if not isinstance(value, int) or isinstance(value, bool):
                raise InvalidProposal(f"'resolved_threads[{i}]' deve ser o número de um fio em aberto.")
            if value not in open_ids:
                raise InvalidProposal(f"O fio {value} não está entre os fios em aberto do Quadro.")
            resolved.add(value)
        merged = merge(board, scene=scene, updates=updates, left=left, new_threads=new_threads, resolved=resolved,
                       player_name=player_name)
        if len(merged["present"]) > PRESENT_MAX:
            raise InvalidProposal(f"O Quadro teria mais de {PRESENT_MAX} pessoas presentes; use 'left' para quem saiu.")
        if sum(1 for t in merged["threads"] if t["status"] == THREAD_OPEN) > OPEN_THREADS_MAX:
            raise InvalidProposal(
                f"O Quadro teria mais de {OPEN_THREADS_MAX} fios em aberto; resolva fios ou não crie novos."
            )
        merged["records"] = _records(data, allowed=allowed, reply_key=reply_key, registered=registered,
                                     player_key=player_key, real=real, unknown=unknown)
        return merged

    return FillPlan(kind=KIND, messages=messages, schema=schema(), parse=parse)


def _items(value: Any, field: str, keys: tuple[str, ...], optional: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    out = []
    for i, item in enumerate(_list(value, field, RECORDS_MAX)):
        if not isinstance(item, dict) or not set(keys) <= set(item) <= set(keys) | set(optional):
            raise InvalidProposal(f"'{field}[{i}]' deve ser um objeto com exatamente as chaves {', '.join(keys)}"
                                  + (f" (e, opcional, {', '.join(optional)})." if optional else "."))
        out.append(item)
    return out


def _choice(value: Any, field: str) -> str:
    if value not in CONFIDENCES:
        raise InvalidProposal(f"'{field}' deve ser um de: {', '.join(CONFIDENCES)}.")
    return value


def _records(
    data: dict[str, Any], *, allowed: set[str], reply_key: str, registered: dict[str, str], player_key: str | None,
    real: Callable[[str], str] = lambda n: n, unknown: Mapping[str, str] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Valida ``new_npcs``, ``npc_memories``, ``knowledge``, ``discoveries`` e ``names_found`` (no máximo
    :data:`RECORDS_MAX` de cada)."""
    unknown = unknown or {}
    new_npcs: list[dict[str, str]] = []
    new_keys: set[str] = set()
    for i, item in enumerate(_items(data["new_npcs"], "new_npcs", NEW_NPC_FIELDS, NEW_NPC_OPTIONAL)):
        name = real(_line(item["name"], f"new_npcs[{i}].name", NPC_NAME_MAX, required=True))
        role = _line(item["role"], f"new_npcs[{i}].role", ROLE_MAX, required=True)
        gender = item.get("gender") or ""
        if gender not in (*GENDERS, ""):
            raise InvalidProposal(f"'new_npcs[{i}].gender' deve ser 'mulher', 'homem' ou vazio.")
        key = name_key(name)
        if key == player_key:
            raise InvalidProposal(f"'{name}' é o personagem do jogador, não um NPC.")
        if key in new_keys:
            raise InvalidProposal(f"'{name}' aparece duas vezes em 'new_npcs'.")
        if key not in allowed and key not in registered and not _mentioned(key, reply_key):
            raise InvalidProposal(
                f"'{name}' não aparece no texto da resposta do Narrador nem entre os nomes conhecidos; "
                "não invente pessoas."
            )
        new_keys.add(key)
        if key not in registered:  # já registrado: ignorado (a ficha dele não muda)
            new_npcs.append({"name": name, "role": role, "gender": gender})
    memories: list[dict[str, str]] = []
    for i, item in enumerate(_items(data["npc_memories"], "npc_memories", MEMORY_FIELDS)):
        name = real(_line(item["npc"], f"npc_memories[{i}].npc", NPC_NAME_MAX, required=True))
        key = name_key(name)
        if key == player_key:
            raise InvalidProposal(
                f"'{name}' é o personagem do jogador; o que ele descobre vai em 'knowledge', não em 'npc_memories'."
            )
        if key not in registered and key not in new_keys:
            raise InvalidProposal(
                f"'{name}' não é um NPC registrado; se ele apareceu no texto agora, registre-o em 'new_npcs'."
            )
        memories.append({
            "npc": registered.get(key, name),
            "text": _line(item["text"], f"npc_memories[{i}].text", MEMORY_MAX, required=True),
            "confidence": _choice(item["confidence"], f"npc_memories[{i}].confidence"),
        })
    facts: list[dict[str, Any]] = []
    for i, item in enumerate(_items(data["knowledge"], "knowledge", KNOWLEDGE_FIELDS, KNOWLEDGE_OPTIONAL)):
        people: list[str] = []
        for j, raw in enumerate(_list(item.get("people", []), f"knowledge[{i}].people", PEOPLE_MAX)):
            key = name_key(real(_line(raw, f"knowledge[{i}].people[{j}]", NPC_NAME_MAX)))
            # Vínculo registro–NPC: só NPCs registrados (ou novos desta resposta); o resto é descartado.
            if key and key != player_key and (key in registered or key in new_keys):
                person = registered.get(key) or next(n["name"] for n in new_npcs if name_key(n["name"]) == key)
                if person not in people:
                    people.append(person)
        facts.append({
            "subject": _line(item["subject"], f"knowledge[{i}].subject", SUBJECT_MAX, required=True),
            "text": _line(item["text"], f"knowledge[{i}].text", KNOWLEDGE_MAX, required=True),
            "origin": _choice(item["origin"], f"knowledge[{i}].origin"),
            "people": people,
        })
    found: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for i, item in enumerate(_items(data["discoveries"], "discoveries", DISCOVERY_FIELDS)):
        name = real(_line(item["name"], f"discoveries[{i}].name", NPC_NAME_MAX, required=True))
        key = name_key(name)
        if key == player_key:
            raise InvalidProposal(f"'{name}' é o personagem do jogador, não um NPC.")
        if key not in registered and key not in new_keys:
            raise InvalidProposal(f"'{name}' não é um NPC registrado; só NPCs registrados têm ficha a descobrir.")
        block = item["block"]
        if block not in BLOCK_NAMES:
            raise InvalidProposal(f"'discoveries[{i}].block' deve ser um de: {', '.join(BLOCK_NAMES)}.")
        if (key, block) not in seen:
            seen.add((key, block))
            found.append({"name": registered.get(key, name), "block": block})
    names: list[dict[str, str]] = []
    for i, item in enumerate(_items(data["names_found"], "names_found", NAME_FOUND_FIELDS)):
        name = real(_line(item["npc"], f"names_found[{i}].npc", NPC_NAME_MAX, required=True))
        how = item["how"]
        if how not in NAME_HOWS:
            raise InvalidProposal(f"'names_found[{i}].how' deve ser um de: {', '.join(NAME_HOWS)}.")
        key = name_key(name)
        # Só quem a personagem ainda não conhece pelo nome, com o nome escrito na resposta (senão, descartado).
        if key in unknown and _mentioned(key, reply_key) and all(name_key(n["npc"]) != key for n in names):
            names.append({"npc": registered.get(key, name), "how": how})
    return {"new_npcs": new_npcs, "npc_memories": memories, "knowledge": facts, "discoveries": found,
            "names_found": names}


def merge(
    board: dict[str, Any],
    *,
    scene: dict[str, str],
    updates: list[dict[str, str]],
    left: set[str],
    new_threads: list[str],
    resolved: set[int],
    player_name: str | None = None,
) -> dict[str, Any]:
    """O Quadro novo: ``board`` com as mudanças validadas. Linhas corrigidas pelo jogador não mudam."""
    out = {key: board.get(key) for key in ("scene_id", "message_id", "revision", "updated_at")}
    for key in ("place", "moment", "weather"):
        out[key] = scene.get(key) or board.get(key) or ""
    present = [dict(p) for p in board["present"]]
    index = {name_key(p["name"]): p for p in present}
    has_player = any(p["is_player"] for p in present)
    for u in updates:
        key = name_key(u["name"])
        row = index.get(key)
        if row is None:
            is_player = not has_player and player_name is not None and key == name_key(player_name)
            row = {"name": u["name"], "is_player": is_player, **{f: "" for f in STATE_FIELDS}, "corrected": False}
            present.append(row)
            index[key] = row
            has_player = has_player or is_player
        elif row["corrected"]:
            continue
        for f in STATE_FIELDS:
            if u[f]:
                row[f] = u[f]
    present = [p for p in present if p["is_player"] or p["corrected"] or name_key(p["name"]) not in left]
    threads = [dict(t) for t in board["threads"]]
    open_keys = {name_key(t["text"]) for t in threads if t["status"] == THREAD_OPEN}  # antes de resolver
    for t in threads:
        if t.get("id") in resolved and not t["corrected"] and t["status"] == THREAD_OPEN:
            t["status"] = THREAD_RESOLVED
    for text in new_threads:
        if name_key(text) not in open_keys:
            open_keys.add(name_key(text))
            threads.append({"id": None, "text": text, "status": THREAD_OPEN, "corrected": False})
    out["present"] = present
    out["threads"] = threads
    return out


def empty_update() -> dict[str, Any]:
    """Uma resposta válida que não muda nada (o provedor falso a devolve por padrão)."""
    return {"place": "", "moment": "", "weather": "", "present": [], "left": [], "new_threads": [],
            "resolved_threads": [], "new_npcs": [], "npc_memories": [], "knowledge": [], "discoveries": [],
            "names_found": []}


__all__ = [
    "FIELDS",
    "KIND",
    "NEW_THREADS_MAX",
    "OPEN_THREADS_MAX",
    "PRESENT_MAX",
    "RECORDS_MAX",
    "SCHEMA_TITLE",
    "SYSTEM",
    "board_text",
    "empty_update",
    "merge",
    "prepare",
    "schema",
]
