"""Rodada 3 dos NPCs: nome, identificador e descrição separados (``09-tela-da-jornada.md``, item 2.9).

Regras do identificador, sorteio do nome quando a proposta só traz descrição, descoberta do nome pelo
extrator (e desfazer ao regenerar), vínculo registro–NPC no "O que sei", marca "novo" do Diário,
migração ``journey/0011`` dos NPCs antigos, varredura das rotas (o nome não descoberto nunca sai) e o
cenário do Osvaldo e da Nessa com o provedor falso.
"""

from __future__ import annotations

import asyncio
import json
import random
import re
import shutil
import sqlite3
import time

import pytest

from henduran.narrative import board as board_engine
from henduran.narrative import cast as cast_engine
from henduran.narrative import context as ctx
from henduran.narrative import scene as engine
from henduran.narrative.scene import InvalidProposal
from henduran.providers.fake import FakeNarratorProvider
from henduran.services import narration
from henduran.services import npcs as npc_service
from henduran.storage import events as event_store
from henduran.storage import npcs as npc_store
from henduran.storage import scene_board as board_store
from henduran.storage import scenes as store

from .test_api_narration import _no_journey_left_open, call, history, make, open_new_journey, stream  # noqa: F401
from .test_narrative import create, env  # noqa: F401
from .test_npcs import add_npc, fact, ingredients, memory, settle
from .test_scene_board import PLAYER, reply, system_of, update


def found(npc: str, how: str = "se apresentou") -> dict:
    return {"npc": npc, "how": how}


# ------------------------------------------------------------------ identificador (puro)
def test_identificador_minuscula_limite_artigo_e_reserva():
    assert cast_engine.normalize_alias("A Jovem Pastora") == "jovem pastora"
    assert cast_engine.normalize_alias("  O   ferreiro, de ") == "ferreiro"  # pontuação e conector no fim saem
    assert cast_engine.normalize_alias("uma velha senhora de capa cinzenta") == "velha senhora de capa"
    long = cast_engine.normalize_alias("Ouvidos pesados rumoreando em discussões no pátio")
    assert long == "ouvidos pesados" and len(long) <= cast_engine.ALIAS_MAX
    assert len(cast_engine.normalize_alias("x" * 60)) == cast_engine.ALIAS_MAX
    for empty in ("", "   ", None, "...", "o"):
        got = cast_engine.normalize_alias(empty)
        assert got == ("o" if empty == "o" else cast_engine.ALIAS_FALLBACK)
    assert cast_engine.unique_alias("guarda", {"guarda"}) == "guarda 2"
    assert cast_engine.unique_alias("guarda", {"guarda", "guarda 2"}) == "guarda 3"
    base = "a" * 24
    assert cast_engine.unique_alias(base, {base}) == "a" * 22 + " 2"
    assert cast_engine.article("mulher") == "a" and cast_engine.article("homem") == "o"


@pytest.mark.parametrize(("text", "descriptive"), [
    ("Osvaldo", False), ("Mestre Aldo da Ponte", False), ("Nessa", False),
    ("o ferreiro", True), ("Uma figura de teste", True), ("Ouvidos pesados rumoreando", True),
    ("guarda", True), ("Velho Tomas", False), ("Guarda da cidade", True), ("A Bruxa Velha Do Pântano Azul", True),
])
def test_descricao_ou_nome(text, descriptive):
    assert cast_engine.looks_descriptive(text) is descriptive


def test_proposta_so_com_descricao_sorteia_o_nome_real():
    npcs = [{"id": 1, "name": "Osvaldo", "alias": "jovem pastora", "role": "estalajadeiro", "home_place_id": None,
             "last_seen_at": "1"}]
    members = cast_engine.plan_cast(
        random.Random(3), participants=[
            {"name": "", "alias": "Jovem Pastora", "descriptor": "Uma jovem pastora perto do fogo."},
            {"name": "Ilka", "alias": "viajante", "descriptor": ""},
        ], npcs=[], place_id=None, place_type="vila", player_name=PLAYER)
    shepherd, ilka = members
    assert shepherd.name_known is False and shepherd.descriptor == "Uma jovem pastora perto do fogo."
    assert shepherd.alias == "jovem pastora" and not cast_engine.looks_descriptive(shepherd.name)
    assert shepherd.new.role == "pastora" and shepherd.new.gender == "mulher"  # a frase decide o gênero
    assert cast_engine.role_and_gender_in_text("o velho ferreiro") == ("ferreiro", "homem")
    assert cast_engine.role_and_gender_in_text("um guarda") == ("guarda", None)
    assert ilka.name == "Ilka" and ilka.name_known is True and ilka.alias == "viajante"
    # Identificador já usado por outro NPC da Jornada: o novo ganha " 2" (o participante com nome não casa
    # pelo identificador).
    again = cast_engine.plan_cast(random.Random(3), participants=[{"name": "Bea", "alias": "jovem pastora",
                                                                   "descriptor": ""}],
                                  npcs=npcs, place_id=None, place_type="vila", player_name=PLAYER)
    assert again[0].name == "Bea" and again[0].alias == "jovem pastora 2"
    # Sem nome, o identificador encontra o NPC que já existe.
    reuse = cast_engine.plan_cast(random.Random(3), participants=[{"name": "", "alias": "jovem pastora",
                                                                   "descriptor": "x"}],
                                  npcs=npcs, place_id=None, place_type="vila", player_name=PLAYER)
    assert reuse[0].npc_id == 1


def test_identificador_unico_no_banco(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        with journey.db.transaction() as tx:
            a = npc_store.insert_npc(tx, ingredients("Ana"), origin="elenco", home_place_id=None, scene_id=None,
                                     message_id=None, pending=False, now="t", alias="A Jovem Pastora")
            b = npc_store.insert_npc(tx, ingredients("Bia"), origin="elenco", home_place_id=None, scene_id=None,
                                     message_id=None, pending=False, now="t", alias="jovem pastora")
            c = npc_store.insert_npc(tx, ingredients("Cid"), origin="elenco", home_place_id=None, scene_id=None,
                                     message_id=None, pending=False, now="t", alias="...")
            d = npc_store.insert_npc(tx, ingredients("Dora"), origin="elenco", home_place_id=None, scene_id=None,
                                     message_id=None, pending=False, now="t", name_known=False)
        got = {i: npc_store.get_npc(journey.db, i)["alias"] for i in (a, b, c, d)}
        assert got == {a: "jovem pastora", b: "jovem pastora 2", c: "desconhecido", d: "ferreiro"}
        assert npc_store.name_found(journey.db, a)["source"] == "elenco" and npc_store.name_found(journey.db, d) is None
        with pytest.raises(sqlite3.IntegrityError):
            journey.db.execute(f"UPDATE npcs SET alias = 'jovem pastora' WHERE id = {b}")
        with pytest.raises(sqlite3.IntegrityError):
            journey.db.execute(f"UPDATE npcs SET alias = '{'x' * 25}' WHERE id = {b}")
        with pytest.raises(sqlite3.IntegrityError):  # o nome não pode ser espiado
            journey.db.execute(f"INSERT INTO npc_peeks (npc_id, block, created_at) VALUES ({a}, 'nome', 't')")


# ------------------------------------------------------------------ extrator (puro)
def plan_names(reply_text: str):
    board = board_store.initial_board(scene_id=1, player_name=PLAYER, participants=["Osvaldo", "Nessa"],
                                      place="Estalagem", moment="Tarde")
    return board_engine.prepare(board=board, player_text="Como você se chama?", reply_text=reply_text,
                                player_name=PLAYER, participants=["Osvaldo", "jovem pastora"],
                                npc_names=["Osvaldo", "Nessa"],
                                aliases={"estalajadeiro": "Osvaldo", "jovem pastora": "Nessa"},
                                unknown_names={"Nessa": "jovem pastora"})


def test_extrator_descobre_nome_e_liga_registros():
    plan = plan_names('"Me chamo Nessa", diz a jovem pastora.')
    assert "Nessa: jovem pastora" in plan.messages[1]["content"] and "names_found" in plan.messages[0]["content"]
    rec = plan.parse(update(
        names_found=[found("Nessa"), found("Osvaldo", "alguém disse"), found("jovem pastora")],
        knowledge=[{**fact("Pastora", "Perdeu o rebanho"), "people": ["jovem pastora", "Gorvak", PLAYER]},
                   fact("Estrada", "Está fechada")],
        present=[{"name": "jovem pastora", "posture": "de pé", "position": "", "holding": "", "mood": ""}],
    ))
    # Osvaldo já é conhecido (descartado); "jovem pastora" é o identificador da Nessa (repetido, descartado).
    assert rec["records"]["names_found"] == [found("Nessa")]
    assert rec["records"]["knowledge"][0]["people"] == ["Nessa"]  # Gorvak e a personagem: descartados
    assert rec["records"]["knowledge"][1]["people"] == []
    assert [p["name"] for p in rec["present"]] == [PLAYER, "Osvaldo", "Nessa"]  # sem "jovem pastora" repetida
    assert rec["present"][2]["posture"] == "de pé"
    # O nome não aparece na resposta: descartado (o motor não confia só no extrator).
    assert plan_names("A jovem pastora sorri.").parse(update(names_found=[found("Nessa")]))["records"]["names_found"] == []
    for changes, reason in (
        ({"names_found": [found("Nessa", "adivinhou")]}, "deve ser um de"),
        ({"names_found": [{"npc": "Nessa"}]}, "exatamente as chaves"),
        ({"names_found": [found("Nessa")] * 4}, "mais de 3"),
        ({"knowledge": [{**fact("a", "b"), "people": ["x"] * 4}]}, "mais de 3"),
    ):
        with pytest.raises(InvalidProposal) as err:
            plan_names("Nessa").parse(update(**changes))
        assert reason in str(err.value)


# ------------------------------------------------------------------ cenário Osvaldo e Nessa (provedor falso)
def nessa_proposal() -> str:
    return json.dumps({"title": "Noite na estalagem", "motive": "Uma pastora pede abrigo ao estalajadeiro.",
                       "participants": [
                           {"name": "Osvaldo", "alias": "estalajadeiro", "descriptor": "O dono da estalagem."},
                           {"name": "", "alias": "a jovem pastora",
                            "descriptor": "Uma jovem pastora encolhida perto do fogo."},
                       ]}, ensure_ascii=False)


async def test_cenario_osvaldo_e_nessa(env, monkeypatch):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    names = iter(["Nessa", "Tharen", "Corvo"])
    monkeypatch.setattr(cast_engine, "make_name", lambda rng, used: (n := next(names), used.add(n.casefold()))[0])
    with journeys.open_journey(summary.id) as journey:
        provider = FakeNarratorProvider(delay=0, reply="Osvaldo acena. A jovem pastora baixa os olhos.",
                                        completions=[nessa_proposal()])
        plan = await asyncio.to_thread(narration.prepare_opening, journey)
        events = [e async for e in narration.run_opening(provider, journey, plan, asyncio.Event())]
        sid = events[-1][1]["scene"]["id"]
        assert events[-1][1]["scene"]["participants"] == ["Osvaldo", "jovem pastora"]
        await settle(journey, sid)
        nessa = npc_store.find_by_name(journey.db, "Nessa")
        osvaldo = npc_store.find_by_name(journey.db, "Osvaldo")
        assert nessa["alias"] == "jovem pastora" and nessa["descriptor"] == "Uma jovem pastora encolhida perto do fogo."
        assert npc_store.name_found(journey.db, int(nessa["id"])) is None
        assert npc_store.name_found(journey.db, int(osvaldo["id"]))["source"] == "elenco"
        opening_system = system_of(provider.stream_calls[0])
        assert f"{ctx.UNKNOWN_NAME_LABEL} jovem pastora" in opening_system
        assert f"{ctx.UNKNOWN_NAME_LABEL} estalajadeiro" not in opening_system
        card = next(n for n in npc_service.npcs_view(journey)["npcs"] if n["id"] == nessa["id"])
        assert card["name"] is None and card["alias"] == "jovem pastora" and card["article"] == "a"

        # O Aduran propõe com o nome: a proposta mostrada ao jogador fica com o identificador.
        hidden = npc_service.hide_unknown_names(journey, engine.AduranProposal(
            title="Nessa volta", motive="Nessa pede ajuda a Osvaldo.",
            participants=(cast_engine.Participant(name="Nessa"),), place_id="lugar-1"))
        assert hidden.title == "jovem pastora volta" and "Nessa" not in hidden.motive and "Osvaldo" in hidden.motive
        assert hidden.participants == (cast_engine.Participant(alias="jovem pastora",
                                                               descriptor=nessa["descriptor"]),)

        # Turno 1: um fato sobre ela (ligado pelo identificador), sem o nome.
        provider.board_completions.append(update(knowledge=[{**fact("Pastora", "Perdeu o rebanho na serra"),
                                                             "people": ["jovem pastora"]}]))
        await reply(provider, journey, "Pergunto à pastora o que houve.")
        await settle(journey, sid)
        assert f"{ctx.UNKNOWN_NAME_LABEL} jovem pastora" in system_of(provider.stream_calls[-1])
        assert [k["text"] for k in npc_store.knowledge_of(journey.db, int(nessa["id"]))] == ["Perdeu o rebanho na serra"]

        # Turno 2: ela se apresenta.
        provider.reply = '"Me chamo Nessa", diz a jovem pastora.'
        provider.board_completions.append(update(names_found=[found("Nessa")]))
        await reply(provider, journey, "Como você se chama?")
        await settle(journey, sid)
        answer = store.all_messages(journey.db)[-1]
        got = npc_store.name_found(journey.db, int(nessa["id"]))
        assert got["source"] == "extrator" and got["how"] == "se apresentou" and got["message_id"] == answer["id"]
        view = npc_service.npc_view(journey, int(nessa["id"]))["npc"]
        assert view["name"] == "Nessa" and view["name_found"]["scene_number"] == 1 and view["alias"] == "jovem pastora"
        assert [k["text"] for k in view["knowledge"]] == ["Perdeu o rebanho na serra",
                                                           "O nome da jovem pastora é Nessa."]
        assert view["knowledge"][1]["people"] == [{"id": nessa["id"], "name": "Nessa", "alias": "jovem pastora",
                                                   "article": "a"}]
        [log] = [e for e in event_store.list_events(journey.db, sid) if e["kind"] == "nome"]
        assert log["data"]["name"] == "Nessa" and log["data"]["message_id"] == answer["id"]
        [line] = npc_service.names_found_view(journey.db)
        assert line == {"message_id": answer["id"], "scene_id": sid, "npc_id": nessa["id"], "name": "Nessa",
                        "alias": "jovem pastora", "article": "a", "how": "se apresentou",
                        "created_at": got["created_at"]}

        # Regenerar a resposta desfaz a descoberta, o registro do nome e a entrada do Log.
        provider.reply = "A jovem pastora fica em silêncio."
        plan = narration.prepare_redo(journey, store.CHANNEL_SCENE, continuing=False)
        [e async for e in narration.run_regenerate(provider, journey, plan, asyncio.Event())]
        await settle(journey, sid)
        assert npc_store.name_found(journey.db, int(nessa["id"])) is None
        assert [k["text"] for k in npc_store.knowledge_of(journey.db, int(nessa["id"]))] == ["Perdeu o rebanho na serra"]
        assert not [e for e in event_store.list_events(journey.db) if e["kind"] == "nome"]
        assert npc_service.names_found_view(journey.db) == []
        await reply(provider, journey, "Espero.")
        assert f"{ctx.UNKNOWN_NAME_LABEL} jovem pastora" in system_of(provider.stream_calls[-1])
        await settle(journey, sid)


# ------------------------------------------------------------------ marca "novo"
def test_marca_novo_pela_abertura_do_diario(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        osvaldo = add_npc(journey, "Osvaldo")
        with journey.db.transaction() as tx:
            npc_store.add_knowledge(tx, "Moinho", "Queimou", "viu", scene_id=None, message_id=None,
                                    now="2026-01-01T00:00:00Z", npc_ids=[osvaldo])
        first = npc_service.open_diary(journey)
        assert first["since"] is None  # nunca aberto: tudo é novo
        assert npc_service.knowledge_view(journey)["subjects"][0]["items"][0]["new"] is True
        time.sleep(0.01)
        second = npc_service.open_diary(journey)
        assert second["since"] == first["opened_at"]
        old = npc_service.knowledge_view(journey)["subjects"][0]["items"][0]
        assert old["new"] is False and old["people"][0]["name"] == "Osvaldo"
        time.sleep(0.01)
        with journey.db.transaction() as tx:
            npc_store.add_knowledge(tx, "Estrada", "Fechada", "viu", scene_id=None, message_id=None,
                                    now=npc_store.diary_marks(tx)["opened_at"] + "9")
        items = [i for g in npc_service.knowledge_view(journey)["subjects"] for i in g["items"]]
        assert [i["new"] for i in items] == [False, True]
        assert npc_service.npcs_view(journey)["npcs"][0]["knowledge_count"] == 1


# ------------------------------------------------------------------ migração dos NPCs antigos
def test_migracao_0011_npcs_antigos(env, monkeypatch):  # noqa: F811
    from henduran.db import migrations as mig_mod

    paths, _, journeys = env
    original = mig_mod.MIGRATIONS_ROOT
    upto10 = paths.root.parent / "sets10"
    shutil.copytree(original, upto10, ignore=shutil.ignore_patterns("__pycache__"))
    for later in (upto10 / "journey").glob("*.sql"):
        if int(later.name[:4]) >= 11:
            later.unlink()
    monkeypatch.setattr(mig_mod, "MIGRATIONS_ROOT", upto10)
    _, summary = create(journeys)
    old = [("Osvaldo", "estalajadeiro"), ("Ouvidos pesados rumoreando em discussões no pátio", "guarda"),
           ("Uma figura de teste", "guarda"), ("Mestre Aldo da Ponte", "Guarda"), ("guarda velho", "mendigo")]
    with journeys.open_journey(summary.id) as journey:
        for name, role in old:
            journey.db.execute(
                "INSERT INTO npcs (name, name_key, role, gender, age, origin, created_at, updated_at) "
                "VALUES (?, ?, ?, 'homem', 'adulto', 'elenco', 't', 't')", (name, " ".join(name.split()).casefold(), role))
        journey.db.execute("INSERT INTO npc_discoveries (npc_id, block, created_at) VALUES (1, 'segredo', 't')")
        journey.db.execute("INSERT INTO player_knowledge (subject, text, origin, created_at) "
                           "VALUES ('Osvaldo', 'Deve ao barão', 'viu', 't')")
        events_before = journey.db.query_all("SELECT id, kind FROM events ORDER BY id")
    monkeypatch.setattr(mig_mod, "MIGRATIONS_ROOT", original)
    with journeys.open_journey(summary.id) as journey:
        rows = {n["name"]: n for n in npc_store.list_npcs(journey.db)}
        expect = {  # name → (unnamed, descriptor, alias)
            "Osvaldo": (False, "", "estalajadeiro"),
            "Ouvidos pesados rumoreando em discussões no pátio": (
                True, "Ouvidos pesados rumoreando em discussões no pátio", "guarda"),
            "Uma figura de teste": (True, "Uma figura de teste", "guarda 2"),
            "Mestre Aldo da Ponte": (False, "", "guarda 3"),
            "guarda velho": (True, "guarda velho", "mendigo"),
        }
        assert {k: (v["unnamed"], v["descriptor"], v["alias"]) for k, v in rows.items()} == expect
        # Com nome: continua conhecido (origem "migracao"); descritivo: sem nome real, nada inventado.
        assert npc_store.name_found(journey.db, int(rows["Osvaldo"]["id"]))["source"] == "migracao"
        assert npc_store.name_found(journey.db, int(rows["Uma figura de teste"]["id"])) is None
        assert npc_store.discoveries(journey.db, 1) == {"segredo": {"scene_id": None, "message_id": None,
                                                                    "created_at": "t"}}
        assert npc_store.knowledge_people(journey.db) == {1: [int(rows["Osvaldo"]["id"])]}
        assert journey.db.query_all("SELECT id, kind FROM events ORDER BY id") == events_before
        cards = {c["id"]: c for c in npc_service.npcs_view(journey)["npcs"]}
        figure = cards[rows["Uma figura de teste"]["id"]]
        assert figure["name"] is None and figure["alias"] == "guarda 2" and figure["descriptor"] == "Uma figura de teste"
        assert cards[rows["Osvaldo"]["id"]]["name"] == "Osvaldo"


# ------------------------------------------------------------------ varredura: o nome nunca vaza
SCAN_ROUTES = ("/journeys/current", "/journeys", "/journeys/current/messages", "/journeys/current/arcs",
               "/journeys/current/events", "/journeys/current/places", "/journeys/current/scene/board",
               "/journeys/current/npcs", "/journeys/current/npcs?filter=nesta_cena",
               "/journeys/current/npcs?filter=fora_da_cena", "/journeys/current/knowledge",
               "/journeys/current/notes", "/journeys/current/npcs/999", "/journeys/current/scenes/1",
               "/journeys/current/scenes/999")


def _scan(srv, names: list[str], npc_ids: list[int]) -> list[str]:
    bodies = [call(srv, "GET", r).text for r in SCAN_ROUTES]
    bodies += [call(srv, "GET", f"/journeys/current/npcs/{i}").text for i in npc_ids]
    bodies.append(call(srv, "POST", "/journeys/current/diary/open").text)
    return [n for n in names if any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", b, re.IGNORECASE) for b in bodies)]




def _unknown_names(messages) -> dict[str, str]:
    """identificador → nome real, lidos da lista que o extrator recebe."""
    line = next(ln for ln in messages[1]["content"].splitlines() if ln.startswith(board_engine.LABEL_UNKNOWN_NAMES))
    rest = line[len(board_engine.LABEL_UNKNOWN_NAMES):].strip()
    if rest == "(nenhum)":
        return {}
    return {alias.strip(): name.strip() for name, _, alias in (p.partition(":") for p in rest.split(", "))}


def test_nome_nao_descoberto_nunca_vaza_pela_api(make):  # noqa: F811
    real: dict[str, str] = {}  # identificador → nome real

    def extractor(messages):  # usa os nomes reais (o extrator os conhece), como um modelo poderia fazer
        real.update(_unknown_names(messages))
        a, b = real["figura de teste"], next(n for k, n in real.items() if k != "figura de teste")
        return update(
            present=[{"name": a, "posture": f"{a} está de pé", "position": "", "holding": "", "mood": ""}],
            npc_memories=[memory(a, f"{a} viu a personagem chegar")],
            knowledge=[{**fact(b, f"{b} vigia a porta"), "people": [b, "figura de teste", "Gorvak"]}],
            new_threads=[f"Por que {a} está aqui?"],
        )

    def maker(messages):  # o Criador também conhece o nome e o escreve na ficha
        from henduran.narrative.npc_maker import default_sheet

        name = re.search(r"^Nome: (.+)$", messages[1]["content"], re.MULTILINE).group(1)
        role = re.search(r"^Papel: (.+)$", messages[1]["content"], re.MULTILINE).group(1)
        return json.dumps({**default_sheet(name, role), "appearance": f"{name} usa um manto.",
                           "secret": f"{name} fugiu de casa."}, ensure_ascii=False)

    provider = FakeNarratorProvider(delay=0, reply="A figura de teste observa a porta.",
                                    board_completions=[extractor], npc_completions=[maker, maker])
    srv = make(provider)
    open_new_journey(srv)
    stream(srv, "/journeys/current/opening")
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and not (
            call(srv, "GET", "/journeys/current/knowledge").json()["subjects"] and len(provider.npc_calls) >= 2):
        time.sleep(0.05)
    time.sleep(0.3)
    assert len(real) == 2 and len(provider.npc_calls) >= 2
    ids = [n["id"] for n in call(srv, "GET", "/journeys/current/npcs").json()["npcs"]]
    names = list(real.values())
    assert _scan(srv, names, ids) == []
    # Os textos dos agentes chegam com o identificador; as pessoas do registro, sem o nome (Gorvak descartado).
    [group] = call(srv, "GET", "/journeys/current/knowledge").json()["subjects"]
    people = group["items"][0]["people"]
    assert len(people) == 2 and all(p["name"] is None for p in people)
    board = call(srv, "GET", "/journeys/current/scene/board").json()["board"]
    assert "figura de teste" in [p["name"] for p in board["present"]]

    # A figura se apresenta: só o nome dela passa a sair; o do outro continua escondido.
    figure, other = real["figura de teste"], next(n for k, n in real.items() if k != "figura de teste")
    provider.reply = f'"Me chamo {figure}", diz a figura de teste.'
    provider.board_completions.append(update(names_found=[found(figure)]))
    stream(srv, "/journeys/current/messages", json={"content": "Quem é você?"})
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and not history(srv)["names_found"]:
        time.sleep(0.05)
    [line] = history(srv)["names_found"]
    assert line["name"] == figure and line["alias"] == "figura de teste"
    card = call(srv, "GET", f"/journeys/current/npcs/{line['npc_id']}").json()["npc"]
    assert card["name"] == figure and card["name_found"]["how"] == "se apresentou" and card["name_new"] is True
    events = call(srv, "GET", "/journeys/current/events").json()["events"]
    assert [e["data"]["name"] for e in events if e["kind"] == "nome"] == [figure]
    assert _scan(srv, [other], ids) == []
    assert _scan(srv, [figure], ids) == [figure]
