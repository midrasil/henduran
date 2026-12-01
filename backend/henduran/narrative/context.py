"""Montagem do contexto enviado ao provedor (ADR-076, "Consequências").

O contexto é montado pelo serviço, nunca pela interface. O Aduran (Narrador
Geral, Fora de Cena) e o Narrador da Cena recebem instruções diferentes sobre o
mesmo estado: Mundo, ficha resumida, período do dia, Cena aberta, resumos das
últimas Cenas encerradas e as últimas mensagens **concluídas** do canal atual
(mensagens canceladas nunca entram).

Os textos do jogador e do Mundo são dados; vão no contexto como estão. A descrição
da Jornada, escrita pelo jogador na Nova Jornada (ADR-077, item 4), entra no estado
geral de todos os contextos, logo depois da ficha.

O Aduran, Fora de Cena, pode sinalizar que a ação declarada pede uma Cena com a
marcação :data:`MARKER` no fim da resposta (ADR-076, item 17); o serviço a remove
e pede a proposta estruturada (:func:`aduran_proposal_context`). Durante uma Cena,
o Aduran recebe só um resumo dela, como referência; o que se fala com ele nunca
entra no contexto do Narrador da Cena.

As instruções que geram texto do chat da Cena (Narrador da Cena e abertura) trazem a
convenção de marcas (:data:`FORMAT_CONVENTION`: ``"fala"``, ``*ação*``, o resto é narração,
sem pensamentos no chat; ``09-tela-da-jornada.md``, item 2.10). A formatação é só visual:
o texto gravado e o que vai no contexto continuam com as marcas, como foram escritos. O chat do
Aduran não usa a convenção (texto normal; decisão do responsável em 2026-11-30).

O Narrador da Cena recebe o **Quadro da Cena** (ADR-078, item 2; :func:`board_brief`) no fim do
bloco de sistema, com a regra "se o texto contradiz o Quadro, o Quadro vence". O Aduran e o
contexto de abertura não o recebem.

**Fichas de NPC** (ADR-078, item 6; ADR-080): o Narrador da Cena (e a abertura da Cena) recebe as
fichas dos NPCs do elenco presentes (:func:`npc_sheets_brief`, no máximo :data:`SHEETS_MAX`, cada uma
com cerca de :data:`SHEET_CHARS` caracteres, inclusive o segredo) logo antes do Quadro, com a ordem de
usar o elenco em vez de criar gente nova sem necessidade. O Aduran recebe a lista curta de todos os
NPCs (:func:`npc_roster_brief`, até :data:`ROSTER_MAX`) e a ficha completa dos citados na conversa.

**Nome desconhecido** (rodada 3 dos NPCs): a ficha leva o nome real (é do motor), mas, enquanto a
personagem não o descobriu, ganha a linha :data:`UNKNOWN_NAME_LABEL` com o identificador (no Narrador
da Cena, na abertura e no Aduran, que conversa direto com o jogador), e a lista do Aduran marca quem a
personagem conhece só pelo identificador. Os participantes da Cena aparecem pelo nome ou, sem nome,
pelo identificador e a frase da Cena (:func:`participants_brief`).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from henduran.narrative.calendar import date_text
from henduran.narrative.cast import participants_of
from henduran.narrative.periods import PERIOD_LABELS
from henduran.narrative.tones import Tone
from henduran.providers.base import ChatMessage
from henduran.storage.scenes import ROLE_NARRATOR

RECENT_MESSAGES = 30  # últimas mensagens concluídas do canal atual no contexto
RECENT_SUMMARIES = 5  # resumos das últimas Cenas encerradas no contexto
SCENE_START_CUE = "(A Cena começa.)"  # abre o diálogo quando a primeira fala é do Narrador
SCENE_REFERENCE_MESSAGES = 10  # últimas mensagens da Cena aberta mostradas ao Aduran, como referência
SCENE_REFERENCE_CHARS = 1000  # cada uma cortada neste tamanho
CONTINUE_CUE = (
    "(Continue o texto anterior exatamente de onde parou, sem repetir nada do que já foi escrito e sem "
    "comentários: só a continuação.)"
)
MARKER = "[[propor_cena]]"  # marcação do Aduran para pedir a proposta de Cena (ADR-076, item 17)

_COMMON_LIMITS = (
    "Limites que valem sempre:\n"
    "- Escreva em português do Brasil.\n"
    "- Nunca decida ações, falas, pensamentos ou sentimentos do personagem do jogador; descreva o mundo e "
    "deixe as escolhas para o jogador.\n"
    "- Não role dados, não peça testes e não invente regras, valores ou mecânicas.\n"
    "- Não inicie combate nesta fase do jogo.\n"
    "- Seu texto não muda o estado do jogo: abrir ou encerrar uma Cena, mudar de lugar ou passar o tempo "
    "só acontecem pelo jogo, não pela sua narração. O período do dia é o informado abaixo; não o mude."
)

FORMAT_CONVENTION = (
    "Formatação do texto do chat (a mesma para você e para o jogador):\n"
    '- Fala de personagem entre aspas: "assim". Ação entre asteriscos: *assim*. O resto é narração, sem marca.\n'
    "- Pensamentos de personagens não são expressos no chat: nem os do personagem do jogador nem os dos outros."
)

ADURAN_INSTRUCTIONS = (
    "Você é Aduran, o Narrador Geral do Henduran, um RPG solo. Agora a conversa está Fora de Cena: é um "
    "diálogo direto entre você e o jogador, para dúvidas, explicações, planos e exploração do que o "
    "personagem sabe do Mundo.\n"
    "- O que o jogador escreve aqui não é fala nem ação do personagem. Não transforme perguntas em ações "
    "dentro da ficção.\n"
    "- Responda de forma clara e direta, como um narrador que conversa com o jogador.\n"
    "- Responda só com o que o personagem sabe: conhecimento comum do Mundo ou o que já foi estabelecido. Não "
    "resolva ações incertas (ainda não há rolagem de dados): não diga se o personagem consegue algo arriscado ou "
    "duvidoso.\n"
    "- Você não abre Cenas por conta própria."
)

ADURAN_PROPOSE_RULE = (
    "Quando o jogador disser o que o personagem vai fazer a seguir e essa ação pedir uma Cena (é incerta ou "
    "arriscada, ou envolve interagir com pessoas ou com um lugar específico), responda normalmente e termine a "
    f"resposta com a marcação {MARKER} sozinha na última linha. O jogo então propõe a Cena ao jogador, que decide "
    "se ela começa. Se a ação não pedir uma Cena, responda sem a marcação."
)

ADURAN_DURING_SCENE = (
    "Há uma Cena em andamento, conduzida por outro narrador. Você não narra essa Cena, não continua a história "
    "dela e nada do que se fala aqui acontece nela. Use o resumo abaixo só como referência para responder às "
    "dúvidas do jogador. Não proponha Cenas agora."
)

# Quadro da Cena (ADR-078, item 2). Textos isolados: o idioma das instruções internas ainda está em aberto (ADR-079).
BOARD_HEADING = "Quadro da Cena (estado narrativo atual, mantido pelo jogo):"
BOARD_RULE = "Se o texto das mensagens contradiz o Quadro, o Quadro vence."
BOARD_LABELS = {
    "place": "Lugar",
    "moment": "Momento",
    "weather": "Clima",
    "present": "Presentes:",
    "player": "personagem do jogador",
    "posture": "postura",
    "position": "posição",
    "holding": "segura",
    "mood": "humor",
    "threads": "Fios em aberto:",
}

# Fichas de NPC (ADR-078, item 6; ADR-080). Textos isolados (ADR-079).
SHEETS_MAX = 4  # fichas no contexto do Narrador da Cena
SHEET_CHARS = 600  # cerca de 150 tokens por ficha
ROSTER_MAX = 30  # NPCs na lista curta do Aduran
CAST_HEADING = "Elenco da Cena (fichas mantidas pelo jogo):"
CAST_RULE = (
    "Quando a Cena pedir alguém, use estas pessoas; não crie gente nova sem necessidade. Mantenha a voz, os "
    "traços, a atitude e o que cada uma sabe. Os segredos são só para você: não os revele sem um motivo na história."
)
UNKNOWN_LABEL = "A personagem do jogador ainda não conhece"
UNKNOWN_RULE = "não trate como sabido por ela"
UNKNOWN_NAME_LABEL = "A personagem do jogador ainda não sabe o nome de"
UNKNOWN_NAME_RULE = "chame essa pessoa pela descrição até o nome aparecer na história"
ROSTER_UNKNOWN_NAME = "a personagem não sabe o nome; para ela, é"
BLOCK_LABELS = {"personalidade": "a personalidade", "motivacoes": "as motivações", "segredo": "o segredo"}
ROSTER_HEADING ="NPCs conhecidos na Jornada (nome, papel, onde costuma estar; só referência):"
MENTIONED_HEADING = "Fichas dos NPCs citados na conversa (só referência):"
SHEET_LABELS = {
    "voice": "Voz",
    "sample_line": "Fala",
    "wants": "Quer",
    "fears": "Teme",
    "secret": "Segredo",
    "memories": "Lembra",
    "mannerisms": "Trejeitos",
    "never_would": "Nunca faria",
    "appearance": "Aparência",
    "state": "Estado",
    "attitude": "atitude com o personagem do jogador",
    "descriptor": "Na Cena em que apareceu",
}

SCENE_INSTRUCTIONS = (
    "Você é o Narrador da Cena no Henduran, um RPG solo. Há uma Cena aberta: descreva o ambiente, os "
    "acontecimentos e os personagens não jogadores, e reaja ao que o personagem do jogador faz e diz.\n"
    "- O jogador declara as ações e falas do personagem dele; você interpreta o mundo e os outros.\n"
    "- Mantenha a Cena no lugar, no momento e na situação informados.\n"
    "- Você pode sugerir que a Cena chegou a um bom ponto de encerramento, mas não a encerre: quem encerra é "
    "o jogador."
)


def place_by_id(
    world: dict[str, Any] | None, place_id: str | None, extra: Iterable[dict[str, Any]] = ()
) -> dict[str, Any] | None:
    """O lugar ``place_id`` no conteúdo do Mundo ou entre os lugares da Jornada (``extra``), ou ``None``."""
    if not place_id:
        return None
    found = next((p for p in (world or {}).get("places", []) if p.get("id") == place_id), None)
    if found is None:
        found = next((p for p in extra if p.get("id") == place_id), None)
    return found


def period_label(day_period: str | None) -> str:
    return PERIOD_LABELS.get(day_period or "", day_period or "desconhecido")


def world_brief(world: dict[str, Any] | None) -> str:
    """Resumo do Mundo: nome, época, tom, calendário, religiões e lugares."""
    if not world:
        return "Mundo: (indisponível)"
    lines = [f"Mundo: {world.get('name', '')}"]
    era = world.get("era") or {}
    lines.append(f"Época: {era.get('name', '')}. {era.get('description', '')}".strip())
    tone = world.get("tone") or {}
    lines.append(f"Tom do Mundo: {tone.get('name', '')}. {tone.get('description', '')}".strip())
    cal = world.get("calendar") or {}
    months = ", ".join(m.get("name", "") for m in cal.get("months", []))
    weekdays = ", ".join(cal.get("weekdays", []))
    lines.append(
        f"Calendário: {cal.get('name', '')}, {cal.get('era_label', '')}. Meses: {months}. Dias da semana: {weekdays}."
    )
    religions = world.get("religions", [])
    if religions:
        lines.append("Religiões:")
        lines += [f"- {r.get('name', '')} ({r.get('domain', '')}): {r.get('description', '')}" for r in religions]
    places = world.get("places", [])
    if places:
        lines.append("Lugares:")
        lines += [f"- {p.get('name', '')} ({p.get('type', '')}): {p.get('description', '')}" for p in places]
    return "\n".join(lines)


def character_brief(sheet: dict[str, Any] | None) -> str:
    """Ficha resumida: nome, Conceito, aparência, histórico, Ambição, Desejo e Convicções."""
    if not sheet:
        return "Personagem do jogador: (sem ficha)"
    lines = [
        f"Personagem do jogador: {sheet.get('name', '')}",
        f"Conceito: {sheet.get('concept', '')}",
    ]
    if sheet.get("appearance"):  # opcional (migração journey/0006)
        lines.append(f"Aparência: {sheet['appearance']}")
    lines.append(f"Histórico: {sheet.get('history', '')}")
    for key, label in (("age", "Idade"), ("height", "Altura"), ("origin", "Origem"), ("personality", "Personalidade")):
        if sheet.get(key):
            lines.append(f"{label}: {sheet[key]}")
    ambition = (sheet.get("ambition") or {}).get("text")
    desire = (sheet.get("desire") or {}).get("text")
    if ambition:
        lines.append(f"Ambição: {ambition}")
    if desire:
        lines.append(f"Desejo: {desire}")
    convictions = sheet.get("convictions") or []
    if convictions:
        lines.append("Convicções:")
        lines += [f"- {c.get('text', '')} (Pilar: {c.get('pillar', '')})" for c in convictions]
    return "\n".join(lines)


def place_brief(place: dict[str, Any] | None, fallback_id: str | None = None) -> str:
    if place is None:
        return f"Lugar: {fallback_id or 'desconhecido'}"
    return f"Lugar: {place.get('name', '')} ({place.get('type', '')}). {place.get('description', '')}"


def known_places_brief(world: dict[str, Any] | None, places: Iterable[dict[str, Any]] = ()) -> str:
    """Lugares conhecidos (Mundo e Jornada), com o id, para a proposta de Cena do Aduran."""
    items = [*(world or {}).get("places", []), *places]
    lines = [f"- id {p.get('id', '')}: {p.get('name', '')} ({p.get('type', '')})" for p in items]
    return "Lugares conhecidos:\n" + ("\n".join(lines) if lines else "(nenhum)")


def participants_brief(items: Iterable[Any] | None) -> str:
    """Os participantes da Cena para o prompt: o nome ou, sem nome, o identificador e a frase da Cena."""
    out = []
    for p in participants_of(items):
        if p.name:
            out.append(p.name)
        else:
            out.append(f"{p.alias} ({p.descriptor})" if p.descriptor and p.descriptor != p.alias else p.alias)
    return ", ".join(out)


def scene_brief(
    scene: dict[str, Any],
    world: dict[str, Any] | None,
    places: Iterable[dict[str, Any]] = (),
    *,
    heading: str = "Cena aberta:",
) -> str:
    """Cena aberta (ou proposta): título, lugar, período, motivo e participantes conhecidos."""
    participants = participants_brief(scene.get("participants"))
    head = [heading]
    if scene.get("title"):
        head.append(f"Título: {scene['title']}")
    return "\n".join(
        [
            *head,
            place_brief(place_by_id(world, scene.get("place_id"), places), scene.get("place_id")),
            f"Período do dia: {period_label(scene.get('day_period'))}",
            f"Motivo: {scene.get('motive', '')}",
            "Participantes conhecidos: " + (participants or "nenhum além do personagem"),
        ]
    )


def previous_scenes_brief(scenes: Iterable[dict[str, Any]]) -> str | None:
    items = [s for s in scenes if s.get("summary")]
    if not items:
        return None
    return "Cenas anteriores (resumos):\n" + "\n".join(f"- {s['summary']}" for s in items)


def description_brief(description: str | None) -> str | None:
    """Descrição da Jornada escrita pelo jogador (ADR-077, item 4), ou ``None`` sem descrição."""
    text = (description or "").strip()
    return f"Descrição da Jornada, escrita pelo jogador:\n{text}" if text else None


def _state_block(
    world: dict[str, Any] | None,
    character: dict[str, Any] | None,
    day_period: str | None,
    previous: Iterable[dict[str, Any]] = (),
    *,
    date: dict[str, Any] | None = None,
    description: str | None = None,
) -> list[str]:
    parts = [world_brief(world), character_brief(character)]
    about = description_brief(description)
    if about:
        parts.append(about)
    parts.append(f"Período do dia atual: {period_label(day_period)}")
    when = date_text(date)
    if when:
        parts.append(f"Data atual: {when}")
    prev = previous_scenes_brief(previous)
    if prev:
        parts.append(prev)
    return parts


def board_brief(board: dict[str, Any] | None) -> str | None:
    """O Quadro da Cena para o fim do prompt do Narrador da Cena (``None`` sem Quadro).

    Campos vazios ficam de fora; só os fios em aberto entram. Nada de números de regra.
    """
    if not board:
        return None
    L = BOARD_LABELS
    lines = [BOARD_HEADING, BOARD_RULE]
    for key in ("place", "moment", "weather"):
        if board.get(key):
            lines.append(f"{L[key]}: {board[key]}")
    present = board.get("present") or []
    if present:
        lines.append(L["present"])
        for p in present:
            who = f"{p['name']} ({L['player']})" if p.get("is_player") else p["name"]
            state = "; ".join(f"{L[f]}: {p[f]}" for f in ("posture", "position", "holding", "mood") if p.get(f))
            lines.append(f"- {who}" + (f": {state}" if state else ""))
    threads = [t["text"] for t in board.get("threads") or [] if t.get("status") == "aberto"]
    if threads:
        lines.append(L["threads"])
        lines += [f"- {t}" for t in threads]
    return "\n".join(lines)


def npc_sheet(npc: dict[str, Any], budget: int = SHEET_CHARS) -> str:
    """A ficha narrativa de um NPC para o prompt, com cerca de ``budget`` caracteres: a identidade sempre;
    depois os campos em ordem de importância, enquanto couberem. Nada de números de regra."""
    L = SHEET_LABELS
    about = [npc.get("role") or "", ", ".join(x for x in (npc.get("gender"), npc.get("age")) if x)]
    about += [", ".join(npc.get("traits") or [])]
    if npc.get("attitude"):
        about.append(f"{L['attitude']}: {npc['attitude']}")
    head = f"- {npc.get('name', '')} (" + "; ".join(a for a in about if a) + ")"
    parts: list[str] = []
    memories = "; ".join(f"{m['text']} ({m['confidence']})" for m in npc.get("memories") or [])
    for key in ("descriptor", "voice", "sample_line", "wants", "fears", "secret", "memories", "mannerisms",
                "never_would", "appearance", "state"):
        value = memories if key == "memories" else (npc.get(key) or "")
        if not value:
            continue
        piece = f'{L[key]}: "{value}"' if key == "sample_line" else f"{L[key]}: {value}"
        if len(head) + sum(len(p) + 3 for p in parts) + len(piece) + 3 <= budget:
            parts.append(piece)
    text = head + ("\n  " + " | ".join(parts) if parts else "")
    if npc.get("name_known") is False and npc.get("alias"):  # sempre entra, fora do orçamento dos campos
        text += f"\n  {UNKNOWN_NAME_LABEL} {npc['alias']} ({UNKNOWN_NAME_RULE})."
    unknown = [BLOCK_LABELS[b] for b in npc.get("unknown_blocks") or [] if b in BLOCK_LABELS]
    if unknown:  # descoberta por blocos: sempre entra, fora do orçamento dos campos
        text += f"\n  {UNKNOWN_LABEL}: {', '.join(unknown)} ({UNKNOWN_RULE})."
    return text


def npc_sheets_brief(npcs: Iterable[dict[str, Any]], *, heading: str = CAST_HEADING, rule: str | None = CAST_RULE,
                     limit: int = SHEETS_MAX) -> str | None:
    """As fichas dos NPCs (no máximo ``limit``), ou ``None`` sem NPCs."""
    items = list(npcs)[:limit]
    if not items:
        return None
    lines = [heading]
    if rule:
        lines.append(rule)
    lines += [npc_sheet(n) for n in items]
    return "\n".join(lines)


def npc_roster_brief(npcs: Iterable[dict[str, Any]], place_names: dict[str, str], limit: int = ROSTER_MAX) -> str | None:
    """A lista curta de NPCs para o Aduran (nome, papel e onde costuma estar), ou ``None`` sem NPCs."""
    items = list(npcs)
    if not items:
        return None
    lines = [ROSTER_HEADING]
    for n in items[:limit]:
        where = place_names.get(n.get("home_place_id") or "")
        unknown = f"; {ROSTER_UNKNOWN_NAME} {n['alias']}" if n.get("name_known") is False and n.get("alias") else ""
        lines.append(f"- {n.get('name', '')} ({n.get('role', '')}" + (f"; {where}" if where else "") + unknown + ")")
    if len(items) > limit:
        lines.append(f"(e mais {len(items) - limit})")
    return "\n".join(lines)


def history_messages(history: Iterable[dict[str, Any]]) -> list[ChatMessage]:
    """Converte o histórico gravado (já filtrado) em mensagens do provedor.

    Mensagens seguidas do mesmo papel são unidas, e uma fala inicial do Narrador
    recebe antes uma marcação de início, para que a conversa alterne usuário e
    assistente (exigência de vários modelos locais).
    """
    out: list[ChatMessage] = []
    for item in history:
        role = "assistant" if item["role"] == ROLE_NARRATOR else "user"
        if out and out[-1]["role"] == role:
            out[-1] = {"role": role, "content": out[-1]["content"] + "\n\n" + item["content"]}
        else:
            out.append({"role": role, "content": item["content"]})
    if out and out[0]["role"] == "assistant":
        out.insert(0, {"role": "user", "content": SCENE_START_CUE})
    return out


def _place_line(place: dict[str, Any]) -> str:
    return f"Lugar atual do personagem: {place.get('name', '')} ({place.get('type', '')}). {place.get('description', '')}"


def chat_context(
    *,
    world: dict[str, Any] | None,
    character: dict[str, Any] | None,
    day_period: str | None,
    scene: dict[str, Any] | None,
    history: Iterable[dict[str, Any]],
    previous: Iterable[dict[str, Any]] = (),
    places: Iterable[dict[str, Any]] = (),
    date: dict[str, Any] | None = None,
    current_place: dict[str, Any] | None = None,
    scene_reference: dict[str, Any] | None = None,
    scene_reference_messages: Iterable[dict[str, Any]] = (),
    description: str | None = None,
    board: dict[str, Any] | None = None,
    npcs: Iterable[dict[str, Any]] = (),
    roster: Iterable[dict[str, Any]] = (),
    mentioned: Iterable[dict[str, Any]] = (),
) -> list[ChatMessage]:
    """Contexto de uma resposta no canal atual: Narrador da Cena se ``scene``, senão Aduran.

    Fora de Cena, sem Cena aberta, o Aduran recebe a regra da marcação de proposta. Com
    ``scene_reference`` (há Cena aberta e o jogador fala com o Aduran), ele recebe só o
    resumo da Cena e as últimas mensagens dela, como referência, e a ordem de não narrá-la.
    ``board``: o Quadro da Cena (ADR-078), no **fim** do bloco de sistema, só com ``scene``;
    o Aduran nunca o recebe. ``npcs``: as fichas dos NPCs presentes (Narrador da Cena), logo antes
    do Quadro. ``roster`` e ``mentioned``: a lista de NPCs e as fichas dos citados (Aduran).
    """
    places = list(places)
    if scene is not None:
        parts = [SCENE_INSTRUCTIONS, _COMMON_LIMITS, FORMAT_CONVENTION, *_state_block(world, character, day_period, previous, date=date, description=description)]
        parts.append(scene_brief(scene, world, places))
        sheets = npc_sheets_brief(npcs)
        if sheets:
            parts.append(sheets)
        brief = board_brief(board)
        if brief:
            parts.append(brief)
    else:
        parts = [ADURAN_INSTRUCTIONS, ADURAN_DURING_SCENE if scene_reference is not None else ADURAN_PROPOSE_RULE]
        parts += [_COMMON_LIMITS, *_state_block(world, character, day_period, previous, date=date, description=description)]
        if current_place is not None:
            parts.append(_place_line(current_place))
        if scene_reference is not None:
            parts.append(scene_brief(scene_reference, world, places, heading="Cena em andamento (só referência):"))
            lines = [
                f"{'Narrador' if m['role'] == ROLE_NARRATOR else 'Jogador'}: {m['content'][:SCENE_REFERENCE_CHARS]}"
                for m in scene_reference_messages
            ]
            if lines:
                parts.append("Últimas mensagens da Cena (só referência):\n" + "\n\n".join(lines))
        parts += _aduran_npcs(world, places, roster, mentioned)
    system: ChatMessage = {"role": "system", "content": "\n\n".join(parts)}
    return [system, *history_messages(history)]


def _aduran_npcs(
    world: dict[str, Any] | None,
    places: Iterable[dict[str, Any]],
    roster: Iterable[dict[str, Any]],
    mentioned: Iterable[dict[str, Any]],
) -> list[str]:
    names = {p["id"]: p.get("name", "") for p in (world or {}).get("places", []) if isinstance(p, dict) and "id" in p}
    names.update({p["id"]: p.get("name", "") for p in places if "id" in p})
    out = []
    listed = npc_roster_brief(roster, names)
    if listed:
        out.append(listed)
    sheets = npc_sheets_brief(mentioned, heading=MENTIONED_HEADING, rule=None)
    if sheets:
        out.append(sheets)
    return out


def continue_messages(base: list[ChatMessage], partial: str) -> list[ChatMessage]:
    """Pede a continuação de ``partial`` (a resposta interrompida) a partir do contexto ``base``."""
    return [*base, {"role": "assistant", "content": partial}, {"role": "user", "content": CONTINUE_CUE}]


_TITLE_FIELD = '"title" (o nome curto da Cena, até 80 caracteres)'
_MOTIVE_FIELD = '"motive" (o motivo ou a situação da Cena, em uma ou duas frases, até 300 caracteres)'
_PARTICIPANTS_FIELD = (
    '"participants" (lista de até 6 outros participantes, sem o personagem do jogador; pode ser vazia). Cada '
    'participante é um objeto {"name": "<o nome, só se o personagem do jogador já o sabe; senão "">", '
    '"alias": "<identificador curto, em minúscula, sem artigo, até 24 caracteres, como jovem pastora>", '
    '"descriptor": "<a frase curta que descreve a pessoa nesta Cena, até 160 caracteres>"}. Não ponha '
    'descrição no lugar do nome'
)
_PLACE_FIELD = (
    '"place" (o lugar da Cena: {"kind": "conhecido", "id": "<id de um dos lugares conhecidos>"} ou, se a Cena '
    'acontece num lugar que não está na lista, por exemplo a estrada que sai da cidade, {"kind": "novo", "name": '
    '"<nome, até 100 caracteres, diferente dos conhecidos>", "type": "<tipo, até 40>", "description": "<até 1000>"})'
)


def opening_proposal_context(
    *,
    world: dict[str, Any] | None,
    character: dict[str, Any] | None,
    day_period: str,
    place: dict[str, Any] | None,
    place_id: str,
    tone: Tone,
    date: dict[str, Any] | None = None,
    description: str | None = None,
) -> list[ChatMessage]:
    """Etapa 1 da abertura: pede o título, o motivo e os participantes da Cena inicial, em JSON."""
    system = "\n\n".join(
        [
            SCENE_INSTRUCTIONS,
            _COMMON_LIMITS,
            *_state_block(world, character, day_period, date=date, description=description),
            "A Jornada está começando. Você vai propor a Cena inicial.",
            place_brief(place, place_id),
            f"Tom de partida sorteado: {tone.name} — {tone.description}",
        ]
    )
    request = (
        "Proponha a Cena inicial desta Jornada, no lugar e no período informados, seguindo o tom de partida. "
        f"Responda somente com um objeto JSON com as chaves {_TITLE_FIELD}, {_MOTIVE_FIELD} e {_PARTICIPANTS_FIELD}."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": request}]


def aduran_proposal_context(
    *,
    world: dict[str, Any] | None,
    character: dict[str, Any] | None,
    day_period: str | None,
    history: Iterable[dict[str, Any]],
    previous: Iterable[dict[str, Any]] = (),
    places: Iterable[dict[str, Any]] = (),
    current_place: dict[str, Any] | None = None,
    date: dict[str, Any] | None = None,
    replacing: dict[str, Any] | None = None,
    description: str | None = None,
    roster: Iterable[dict[str, Any]] = (),
    mentioned: Iterable[dict[str, Any]] = (),
) -> list[ChatMessage]:
    """Proposta de Cena do Aduran (depois da marcação): título, lugar, motivo e participantes, em JSON.

    ``history``: a conversa Fora de Cena recente (já com a resposta que trouxe a marcação).
    ``replacing``: a proposta pendente que o jogador pediu para trocar (a nova deve ser outra).
    """
    places = list(places)
    parts = [
        ADURAN_INSTRUCTIONS,
        _COMMON_LIMITS,
        *_state_block(world, character, day_period, previous, date=date, description=description),
    ]
    if current_place is not None:
        parts.append(_place_line(current_place))
    parts.append(known_places_brief(world, places))
    parts += _aduran_npcs(world, places, roster, mentioned)
    system: ChatMessage = {"role": "system", "content": "\n\n".join(parts)}
    request = (
        "A ação que o jogador declarou pede uma Cena. Proponha essa Cena, coerente com o que o jogador disse que o "
        "personagem fará: se ele vai sair de um lugar, a Cena não acontece nesse lugar. Responda somente com um "
        f"objeto JSON com as chaves {_TITLE_FIELD}, {_PLACE_FIELD}, {_MOTIVE_FIELD} e {_PARTICIPANTS_FIELD}."
    )
    if replacing is not None:
        request += (
            f' O jogador pediu outra proposta no lugar desta: "{replacing.get("title", "")}" '
            f'({replacing.get("motive", "")}). Proponha uma alternativa diferente.'
        )
    return [system, *history_messages(history), {"role": "user", "content": request}]


def opening_narration_context(
    *,
    world: dict[str, Any] | None,
    character: dict[str, Any] | None,
    scene: dict[str, Any],
    tone: Tone | None,
    places: Iterable[dict[str, Any]] = (),
    previous: Iterable[dict[str, Any]] = (),
    date: dict[str, Any] | None = None,
    initial: bool = True,
    description: str | None = None,
    npcs: Iterable[dict[str, Any]] = (),
) -> list[ChatMessage]:
    """Etapa 2 da abertura: o texto de abertura, a partir da Cena validada.

    ``initial``: a Cena inicial da Jornada; senão, uma Cena aceita a partir da proposta do Aduran.
    ``npcs``: as fichas do elenco da Cena (ADR-080), no fim do bloco de sistema.
    """
    parts = [
        SCENE_INSTRUCTIONS,
        _COMMON_LIMITS,
        FORMAT_CONVENTION,
        *_state_block(world, character, scene.get("day_period"), previous, date=date, description=description),
        scene_brief(scene, world, places),
    ]
    if tone is not None:
        parts.append(f"Tom de partida: {tone.name} — {tone.description}")
    sheets = npc_sheets_brief(npcs)
    if sheets:
        parts.append(sheets)
    if initial:
        request = (
            "Escreva o texto de abertura desta Cena inicial, em segunda pessoa, apresentando o lugar, o momento e a "
            "situação. Termine deixando a próxima ação para o jogador, sem decidir por ele."
        )
    else:
        request = (
            "Escreva o texto de abertura desta Cena, em segunda pessoa, apresentando o lugar, o momento e a situação "
            "a partir do motivo informado. Termine deixando a próxima ação para o jogador, sem decidir por ele."
        )
    return [{"role": "system", "content": "\n\n".join(parts)}, {"role": "user", "content": request}]


def summary_context(
    *,
    world: dict[str, Any] | None,
    character: dict[str, Any] | None,
    scene: dict[str, Any],
    history: Iterable[dict[str, Any]],
    places: Iterable[dict[str, Any]] = (),
    description: str | None = None,
) -> list[ChatMessage]:
    """Encerramento: pede o resumo da Cena, em JSON."""
    parts = [
        SCENE_INSTRUCTIONS,
        *_state_block(world, character, scene.get("day_period"), description=description),
        scene_brief(scene, world, places),
    ]
    lines = [
        f"{'Narrador' if m['role'] == ROLE_NARRATOR else 'Jogador'}: {m['content']}" for m in history
    ]
    parts.append("Mensagens da Cena:\n" + ("\n\n".join(lines) if lines else "(nenhuma)"))
    request = (
        "O jogador encerrou esta Cena. Escreva um resumo do que aconteceu nela, fiel às mensagens, sem "
        'acrescentar fatos novos. Responda somente com um objeto JSON com a chave "summary" (até 2000 caracteres).'
    )
    return [{"role": "system", "content": "\n\n".join(parts)}, {"role": "user", "content": request}]


__all__ = [
    "ADURAN_DURING_SCENE",
    "ADURAN_INSTRUCTIONS",
    "ADURAN_PROPOSE_RULE",
    "BOARD_HEADING",
    "BOARD_LABELS",
    "BOARD_RULE",
    "CAST_HEADING",
    "CAST_RULE",
    "MENTIONED_HEADING",
    "ROSTER_HEADING",
    "ROSTER_MAX",
    "SHEETS_MAX",
    "SHEET_CHARS",
    "UNKNOWN_NAME_LABEL",
    "CONTINUE_CUE",
    "FORMAT_CONVENTION",
    "MARKER",
    "RECENT_MESSAGES",
    "RECENT_SUMMARIES",
    "SCENE_INSTRUCTIONS",
    "aduran_proposal_context",
    "board_brief",
    "chat_context",
    "character_brief",
    "continue_messages",
    "description_brief",
    "history_messages",
    "known_places_brief",
    "npc_roster_brief",
    "npc_sheet",
    "npc_sheets_brief",
    "participants_brief",
    "opening_narration_context",
    "opening_proposal_context",
    "place_by_id",
    "summary_context",
    "world_brief",
]
