"""NPCs e Diário (ADR-078, item 6; ADR-080; ``docs/main/design/elenco-da-cena.md``).

Sorteio e elenco (puros), migração journey/0009, agente Criador de NPCs (com a reserva por tabela e
o perfil leve), extrator ampliado (NPCs improvisados, memórias e "O que sei"), desfazer ao regenerar,
fichas no prompt do Narrador da Cena e do Aduran, rotas do Diário e o cenário roteirizado do
Osvaldo com o provedor falso.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import sqlite3

import pytest

from henduran.narrative import board as board_engine
from henduran.narrative import cast as cast_engine
from henduran.narrative import cast_tables as T
from henduran.narrative import context as ctx
from henduran.narrative import npc_maker
from henduran.narrative import scene as engine
from henduran.narrative.scene import InvalidProposal
from henduran.providers.fake import FakeNarratorProvider
from henduran.services import narration
from henduran.services import npcs as npc_service
from henduran.services import scene_board as board_service
from henduran.storage import npcs as npc_store
from henduran.storage import scene_board as board_store
from henduran.storage import scenes as store

from .test_api_narration import _no_journey_left_open, call, history, make, open_new_journey, stream  # noqa: F401
from .test_narrative import create, env  # noqa: F401
from .test_scene_board import PLAYER, open_scene, person, reply, system_of, update

LEVE = board_service.PROFILE_LIGHT


async def settle(journey, scene_id=None) -> None:
    for _ in range(3):  # o extrator, depois o Criador (que pode registrar mais trabalho), e de novo
        if scene_id is not None:
            assert await board_service.wait_pending(journey, scene_id, timeout=10)
        assert await npc_service.wait_idle(journey, timeout=10)
        await asyncio.sleep(0)


def memory(npc: str, text: str, confidence: str = "viu") -> dict:
    return {"npc": npc, "text": text, "confidence": confidence}


def fact(subject: str, text: str, origin: str = "viu") -> dict:
    return {"subject": subject, "text": text, "origin": origin}


def ingredients(name: str, role: str = "ferreiro") -> cast_engine.Ingredients:
    return cast_engine.Ingredients(name=name, role=role, gender="homem", age="adulto", traits=("calado", "leal"),
                                   attitude="neutra", wants="paz e sossego", fears="a fome", mannerism="fala baixo")


def add_npc(journey, name: str, *, place_id: str | None = None, seen: str | None = None, role: str = "ferreiro") -> int:
    with journey.db.transaction() as tx:
        npc_id = npc_store.insert_npc(tx, ingredients(name, role), origin="elenco", home_place_id=place_id,
                                      scene_id=None, message_id=None, pending=False, now="t0")
        if seen:
            tx.execute("UPDATE npcs SET last_seen_at = ? WHERE id = ?", (seen, npc_id))
    return npc_id


# ------------------------------------------------------------------ sorteio (puro)
def test_sorteio_deterministico_e_sem_contradicao_de_eixos():
    a = cast_engine.draw_npc(cast_engine.scene_rng("jornada-1", 4), used_names=set(), place_type="estalagem")
    b = cast_engine.draw_npc(cast_engine.scene_rng("jornada-1", 4), used_names=set(), place_type="estalagem")
    c = cast_engine.draw_npc(cast_engine.scene_rng("jornada-1", 5), used_names=set(), place_type="estalagem")
    assert a == b and a != c
    assert a.role in T.ROLES_BY_PLACE_TYPE["estalagem"]
    assert cast_engine.journey_seed("x") == cast_engine.journey_seed("x")  # estável (não usa hash())
    ages, genders, attitudes = set(), set(), set()
    for seed in range(400):
        rng = random.Random(seed)
        npc = cast_engine.draw_npc(rng, used_names=set(), place_type="aldeia")
        axes = [T.AXIS_BY_POLE[t] for t in npc.traits]
        assert len(npc.traits) == 2 and len(set(axes)) == 2  # dois eixos diferentes, um polo de cada
        assert npc.wants in T.WANTS and npc.fears in T.FEARS and npc.mannerism in T.MANNERISMS
        if npc.role in T.FEMININE_ROLES:
            assert npc.gender == T.WOMAN
        if npc.role == "criança curiosa":
            assert npc.age == "criança"
        else:
            assert npc.age in {a for a, _ in T.AGE_WEIGHTS}
        ages.add(npc.age)
        genders.add(npc.gender)
        attitudes.add(npc.attitude)
    assert genders == {"mulher", "homem"} and attitudes == set(T.ATTITUDES)
    assert {"jovem", "adulto", "maduro", "idoso"} <= ages


def test_nome_unico_e_tipo_de_lugar():
    used = {"brenna"}
    names = {cast_engine.draw_npc(random.Random(s), used_names=used, place_type=None).name.casefold()
             for s in range(50)}
    assert len(names) == 50 and "brenna" not in names and names <= used
    assert cast_engine.place_type_key("estalagem") == "estalagem"
    assert cast_engine.place_type_key("Estalagem de beira de estrada") == "estalagem"
    assert cast_engine.place_type_key("ruínas antigas") == "ruína"
    assert cast_engine.place_type_key("pantano") == "pântano"
    assert cast_engine.place_type_key("terminal") == T.GENERIC  # "mina" só no começo de palavra
    assert cast_engine.place_type_key("estrada") == T.GENERIC and cast_engine.place_type_key(None) == T.GENERIC
    assert cast_engine.role_in_text("o velho mercador ambulante") == "mercador ambulante"
    assert cast_engine.role_in_text("Osvaldo") is None


def test_elenco_participantes_lugar_e_novos():
    npcs = [
        {"id": 1, "name": "Osvaldo", "role": "estalajadeiro", "home_place_id": "p1", "last_seen_at": "2"},
        {"id": 2, "name": "Brina", "role": "cozinheira", "home_place_id": "p1", "last_seen_at": "3"},
        {"id": 3, "name": "Tavo", "role": "bardo", "home_place_id": "p1", "last_seen_at": "1"},
        {"id": 4, "name": "Lorna", "role": "guarda", "home_place_id": "p2", "last_seen_at": "9"},
    ]

    def plan(participants=(), place="p1", **kw):
        return cast_engine.plan_cast(random.Random(1), participants=participants, npcs=npcs, place_id=place,
                                     place_type="estalagem", player_name=PLAYER, **kw)

    # Sem participantes: os do lugar, o visto mais recentemente primeiro, até o alvo (2).
    assert [(m.name, m.npc_id) for m in plan()] == [("Brina", 2), ("Osvaldo", 1)]
    # Participante existente vem primeiro; participante novo vira NPC. Texto descritivo (proposta antiga) não
    # vira nome: o nome real é sorteado e fica não descoberto; a frase vai para a descrição.
    got = plan(["lorna", "Um mercador", PLAYER])
    assert [(m.name, m.npc_id) for m in got[:1]] == [("Lorna", 4)]
    assert got[1].name != "Um mercador" and cast_engine.base_role(got[1].new.role) == "mercador"
    assert got[1].descriptor == "Um mercador" and got[1].alias == "mercador" and not got[1].name_known
    assert got[1].from_participant
    assert len(got) == 2
    # No máximo 3, mesmo com mais participantes.
    assert len(plan(["Osvaldo", "Tavo", "Lorna", "Brina"])) == 3
    # Lugar sem NPCs: novos sorteados, sem repetir nome nem papel quando der.
    fresh = plan(place="p9")
    assert len(fresh) == 2 and all(m.new for m in fresh) and fresh[0].new.role != fresh[1].new.role
    assert {m.name.casefold() for m in fresh}.isdisjoint({n["name"].casefold() for n in npcs})


# ------------------------------------------------------------------ banco
def test_migracao_0009_e_restricoes(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        npc_id = add_npc(journey, "Osvaldo")
        bad = [
            "INSERT INTO npcs (name, name_key, role, gender, age, origin, created_at, updated_at) "
            "VALUES ('Outro', 'osvaldo', 'x', 'homem', 'adulto', 'elenco', 't', 't')",  # nome repetido
            "INSERT INTO npcs (name, name_key, role, gender, age, origin, created_at, updated_at) "
            "VALUES ('X', 'x', 'x', 'outro', 'adulto', 'elenco', 't', 't')",
            "INSERT INTO npcs (name, name_key, role, gender, age, origin, created_at, updated_at) "
            "VALUES ('Y', 'y', 'x', 'homem', 'velho', 'elenco', 't', 't')",
            f"UPDATE npcs SET corrected = 'x' WHERE id = {npc_id}",
            f"UPDATE npcs SET secret = '{'a' * 501}' WHERE id = {npc_id}",
            f"INSERT INTO npc_memories (npc_id, text, confidence, created_at) VALUES ({npc_id}, 'a', 'certeza', 't')",
            "INSERT INTO player_knowledge (subject, text, origin, created_at) VALUES ('a', 'b', 'lido', 't')",
            "INSERT INTO player_notes (text, created_at, updated_at) VALUES ('', 't', 't')",
        ]
        for sql in bad:
            with pytest.raises(sqlite3.IntegrityError):
                journey.db.execute(sql)
        columns = {r["name"] for r in journey.db.query_all("PRAGMA table_info(npcs)")}
        assert not columns & {"vida", "vontade", "patamar", "atributos", "pericias", "attributes", "skills"}


# ------------------------------------------------------------------ elenco ao abrir a Cena
async def opening(provider, journey, **kw) -> list:
    plan = await asyncio.to_thread(narration.prepare_opening, journey)
    return [e async for e in narration.run_opening(provider, journey, plan, asyncio.Event(), **kw)]


async def close(provider, journey) -> None:
    plan = await asyncio.to_thread(narration.prepare_close, journey)
    await narration.run_close(provider, journey, plan)


async def accept(provider, journey, **kw) -> list:
    plan = await asyncio.to_thread(narration.prepare_accept, journey)
    return [e async for e in narration.run_accept(provider, journey, plan, asyncio.Event(), **kw)]


def propose(journey, *, participants=(), place_id=None, new_place=None) -> None:
    engine.save_pending_proposal(journey.db, engine.AduranProposal(
        title="Outra Cena", motive="O personagem volta à estalagem.", participants=tuple(participants),
        place_id=place_id, new_place=new_place,
    ))


async def test_abertura_monta_o_elenco_e_o_criador_escreve_as_fichas(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        provider = FakeNarratorProvider(delay=0, reply="Você chega. Uma figura de teste acena.")
        events = await opening(provider, journey)
        scene = events[-1][1]["scene"]
        await settle(journey, scene["id"])
        npcs = npc_store.list_npcs(journey.db)
        assert len(npcs) == 2 and all(n["home_place_id"] == scene["place_id"] for n in npcs)
        assert all(n["origin"] == "elenco" and n["origin_scene_id"] == scene["id"] for n in npcs)
        # O participante sem nome (proposta padrão do provedor falso): nome sorteado, não descoberto; a frase
        # da Cena vira a descrição e nunca o nome.
        figure = npc_store.find_by_alias(journey.db, "figura de teste")
        assert figure["descriptor"] == "Uma figura de teste, perto da porta." and figure["name"] != figure["descriptor"]
        assert not cast_engine.looks_descriptive(figure["name"]) and not figure["unnamed"]
        assert all(npc_store.name_found(journey.db, int(n["id"])) is None for n in npcs)  # o sorteado também
        assert ctx.UNKNOWN_NAME_LABEL + " figura de teste" in system_of(provider.stream_calls[0])
        # Os dois entram no Quadro inicial e na abertura (as fichas), antes da narração.
        names = [p["name"] for p in board_store.load_board(journey.db, scene["id"])["present"]]
        assert names[0] == PLAYER and set(names[1:]) == {n["name"] for n in npcs}
        opening_system = system_of(provider.stream_calls[0])
        assert ctx.CAST_HEADING in opening_system and all(n["name"] in opening_system for n in npcs)
        # O Criador escreveu as fichas (uma chamada por NPC), sem segurar a abertura.
        assert len(provider.npc_calls) == 2
        assert all(n["sheet_source"] == "agente" and not n["sheet_pending"] and n["secret"] for n in npcs)
        assert all(provider.npc_calls[0][0]["content"] == c[0]["content"] for c in provider.npc_calls)  # prefixo fixo
        assert "Nome: " in provider.npc_calls[0][1]["content"]


async def test_criador_falha_ou_perfil_leve_fica_a_reserva_por_tabela(env, caplog):  # noqa: F811
    caplog.set_level(logging.INFO, logger="henduran.services.agents")
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        provider = FakeNarratorProvider(delay=0, reply="Você chega.", npc_completions=["lixo"] * 2)
        events = await opening(provider, journey)
        sid = events[-1][1]["scene"]["id"]
        await settle(journey, sid)
        npcs = npc_store.list_npcs(journey.db)
        failed = [n for n in npcs if n["sheet_source"] == "tabela"]
        assert len(failed) == 1 and len(provider.npc_calls) == 3  # 1 + 1 nova tentativa; o outro deu certo
        [npc] = failed
        assert not npc["sheet_pending"] and npc["wants"] in T.WANTS and npc["fears"] in T.FEARS
        assert npc["mannerisms"] in T.MANNERISMS and npc["secret"] == "" and npc["sample_line"] == ""
        assert "Criador de NPCs" in caplog.text and "chamada(s) ao modelo" in caplog.text  # medição no log
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        provider = FakeNarratorProvider(delay=0, reply="Você chega.")
        events = await opening(provider, journey, agents_profile=LEVE)
        await settle(journey, events[-1][1]["scene"]["id"])
        assert provider.npc_calls == []
        assert all(n["sheet_source"] == "tabela" and not n["sheet_pending"] for n in npc_store.list_npcs(journey.db))


def test_criador_valida_a_ficha():
    npc = {"name": "Osvaldo", "role": "curandeira", "gender": "homem", "age": "adulto", "traits": ["calado", "leal"],
           "attitude": "neutra", "wants": "paz", "fears": "a fome", "mannerisms": "fala baixo"}
    plan = npc_maker.prepare(npc=npc, world={"name": "M", "religions": [{"name": "Fé"}], "places": [{"name": "X"}]},
                             place={"name": "Estalagem", "type": "estalagem"}, motive="Uma conversa.")
    assert plan.messages[0]["content"] == npc_maker.SYSTEM and plan.schema["title"] == npc_maker.SCHEMA_TITLE
    assert "Religiões: Fé" in plan.messages[1]["content"] and "Lugares" not in plan.messages[1]["content"]
    good = npc_maker.default_sheet("Osvaldo", "curandeiro")  # papel ajustado ao gênero
    assert plan.parse(json.dumps(good))["role"] == "curandeiro"
    for change, reason in (
        ({"name": "Osvalda"}, "não troque o nome"),
        ({"role": "ferreiro"}, "'role' deve ser"),
        ({"secret": "Tem 3 pontos de vida a mais."}, "números de regra"),
        ({"voice": "Vontade 4, fala alto."}, "números de regra"),
        ({"appearance": "x" * 241}, "passa de 240"),
        ({"fears": ""}, "não pode ser vazio"),
    ):
        with pytest.raises(InvalidProposal) as err:
            plan.parse(json.dumps({**good, **change}))
        assert reason in str(err.value)
    assert plan.parse(json.dumps({**good, "sample_line": "Três moedas pelo quarto, nem uma a menos."}))


async def test_criador_nao_sobrescreve_campos_corrigidos(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        with journey.db.transaction() as tx:
            npc_id = npc_store.insert_npc(tx, ingredients("Osvaldo"), origin="elenco", home_place_id=None,
                                          scene_id=None, message_id=None, pending=True, now="t")
        npc_service.edit_npc(journey, npc_id, {"wants": "Vender a estalagem", "traits": ["curioso"]})
        provider = FakeNarratorProvider(delay=0)
        npc_service.resume(provider, journey)
        await settle(journey)
        npc = npc_store.get_npc(journey.db, npc_id)
        assert npc["sheet_source"] == "agente" and npc["wants"] == "Vender a estalagem" and npc["traits"] == ["curioso"]
        assert npc["fears"] == "Perder o pouco que tem." and set(npc["corrected"]) == {"wants", "traits"}


# ------------------------------------------------------------------ extrator ampliado
def plan_for(reply_text="Osvaldo serve a cerveja. Uma mulher chamada Ilka entra.", npc_names=("Osvaldo", "Brina")):
    board = board_store.initial_board(scene_id=1, player_name=PLAYER, participants=["Osvaldo"], place="Estalagem",
                                      moment="Tarde")
    return board_engine.prepare(board=board, player_text="Peço uma cerveja.", reply_text=reply_text,
                                player_name=PLAYER, participants=["Osvaldo"], npc_names=npc_names)


def test_extrator_registra_npcs_memorias_e_fatos():
    plan = plan_for()
    assert "NPCs registrados presentes: Osvaldo" in plan.messages[1]["content"]
    new = plan.parse(update(
        new_npcs=[{"name": "Ilka", "role": "viajante"}, {"name": "brina", "role": "cozinheira"}],
        npc_memories=[memory("osvaldo", "A personagem pagou com prata"), memory("Ilka", "Viu a carta", "suspeita")],
        knowledge=[fact("Estalagem", "Osvaldo é o dono", "ouviu dizer")],
    ))
    records = new["records"]
    assert records["new_npcs"] == [{"name": "Ilka", "role": "viajante", "gender": ""}]  # Brina: já registrada
    with_gender = plan.parse(update(new_npcs=[{"name": "Ilka", "role": "viajante", "gender": "mulher"}]))
    assert with_gender["records"]["new_npcs"][0]["gender"] == "mulher"
    assert [m["npc"] for m in records["npc_memories"]] == ["Osvaldo", "Ilka"]
    assert records["knowledge"] == [{**fact("Estalagem", "Osvaldo é o dono", "ouviu dizer"), "people": []}]


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"new_npcs": [{"name": "Gorvak", "role": "guarda"}]}, "não invente pessoas"),
        ({"new_npcs": [{"name": f"Ilka{i}", "role": "x"} for i in range(4)]}, "mais de 3"),
        ({"new_npcs": [{"name": PLAYER, "role": "x"}]}, "personagem do jogador"),
        ({"new_npcs": [{"name": "Ilka", "role": ""}]}, "não pode ser vazio"),
        ({"new_npcs": [{"name": "Ilka"}]}, "exatamente as chaves"),
        ({"new_npcs": [{"name": "Ilka", "role": "x", "gender": "outro"}]}, "'mulher', 'homem' ou vazio"),
        ({"new_npcs": [{"name": "Ilka", "role": "x", "age": "jovem"}]}, "exatamente as chaves"),
        ({"npc_memories": [memory("Gorvak", "x")]}, "não é um NPC registrado"),
        ({"npc_memories": [memory(PLAYER, "x")]}, "'knowledge'"),
        ({"npc_memories": [memory("Osvaldo", "x", "certeza")]}, "deve ser um de"),
        ({"npc_memories": [memory("Osvaldo", f"x{i}") for i in range(4)]}, "mais de 3"),
        ({"knowledge": [fact("a", "b", "lido")]}, "deve ser um de"),
        ({"knowledge": [fact("a" * 81, "b")]}, "passa de 80"),
    ],
)
def test_extrator_recusa_registros_invalidos(changes, reason):
    with pytest.raises(InvalidProposal) as err:
        plan_for().parse(update(**changes))
    assert reason in str(err.value)


async def test_registros_gravados_e_desfeitos_ao_regenerar(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        osvaldo = add_npc(journey, "Osvaldo", role="estalajadeiro")
        sid = open_scene(journey, participants=("Osvaldo",))["id"]
        npc_store_before = {n["name"] for n in npc_store.list_npcs(journey.db)}
        provider = FakeNarratorProvider(delay=0, reply="Osvaldo cochicha com Ilka, uma viajante.", board_completions=[
            update(new_npcs=[{"name": "Ilka", "role": "viajante"}],
                   npc_memories=[memory("Osvaldo", "A personagem perguntou pela carta"), memory("Ilka", "Viu a moeda")],
                   knowledge=[fact("Carta", "Alguém a deixou no balcão")]),
            update(npc_memories=[memory("Osvaldo", "A personagem saiu sem pagar")]),
        ])
        await reply(provider, journey, "Pergunto pela carta.")
        await settle(journey, sid)
        ilka = npc_store.find_by_name(journey.db, "Ilka")
        assert ilka["origin"] == "improviso" and ilka["home_place_id"] == "lugar-1"
        assert ilka["sheet_source"] == "tabela" and ilka["sheet_pending"]  # Criador só na troca de Cena
        assert provider.npc_calls == []
        assert [m["text"] for m in npc_store.memories(journey.db, osvaldo)] == ["A personagem perguntou pela carta"]
        assert [k["text"] for k in npc_store.knowledge(journey.db)] == ["Alguém a deixou no balcão"]
        assert npc_store.get_npc(journey.db, osvaldo)["last_seen_scene_id"] == sid  # presente: visto agora
        # Regenerar: o que a resposta refeita registrou some, e o extrator roda sobre a nova.
        provider.reply = "Osvaldo encolhe os ombros."
        plan = narration.prepare_redo(journey, store.CHANNEL_SCENE, continuing=False)
        [e async for e in narration.run_regenerate(provider, journey, plan, asyncio.Event())]
        await settle(journey, sid)
        assert {n["name"] for n in npc_store.list_npcs(journey.db)} == npc_store_before
        assert [m["text"] for m in npc_store.memories(journey.db, osvaldo)] == ["A personagem saiu sem pagar"]
        assert npc_store.knowledge(journey.db) == []


async def test_improvisado_ja_registrado_nao_muda_e_perfil_leve(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        osvaldo = add_npc(journey, "Osvaldo", role="estalajadeiro")
        npc_service.edit_npc(journey, osvaldo, {"role": "dono da estalagem"})
        sid = open_scene(journey, participants=())["id"]
        provider = FakeNarratorProvider(delay=0, reply="Osvaldo e Ilka conversam.", board_completions=[
            update(new_npcs=[{"name": "Osvaldo", "role": "ladrão"}, {"name": "Ilka", "role": "viajante"}]),
        ])
        plan = await asyncio.to_thread(narration.prepare_reply, journey, "Olho.", None)
        [e async for e in narration.run_reply(provider, journey, plan, asyncio.Event(), agents_profile=LEVE)]
        await settle(journey, sid)
        assert npc_store.get_npc(journey.db, osvaldo)["role"] == "dono da estalagem"
        ilka = npc_store.find_by_name(journey.db, "Ilka")
        assert ilka["role"] == "viajante" and not ilka["sheet_pending"] and ilka["sheet_source"] == "tabela"
        assert provider.npc_calls == []


# ------------------------------------------------------------------ fichas nos prompts
async def test_fichas_so_dos_presentes_no_maximo_4_e_lista_do_aduran(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        names = ["Osvaldo", "Brina", "Tavo", "Lorna", "Dario"]
        for n in [*names, "Ausente"]:
            add_npc(journey, n)
        with journey.db.transaction() as tx:
            tx.execute("UPDATE npcs SET secret = 'Deve dinheiro ao barão.' WHERE name = 'Osvaldo'")
            osvaldo = npc_store.find_by_name(tx, "Osvaldo")
            npc_store.add_memory(tx, int(osvaldo["id"]), "Viu a personagem chegar ferida", "viu", source="extrator",
                                 scene_id=None, message_id=None, now="t")
        sid = open_scene(journey, participants=names)["id"]
        provider = FakeNarratorProvider(delay=0, reply="Resposta.")
        await reply(provider, journey, "Olho em volta.")
        system = system_of(provider.stream_calls[-1])
        sheets = system[system.index(ctx.CAST_HEADING):system.index(ctx.BOARD_HEADING)]
        assert ctx.CAST_RULE in sheets and "Deve dinheiro ao barão." in sheets and "Viu a personagem chegar ferida" in sheets
        listed = [n for n in [*names, "Ausente"] if f"- {n} (" in sheets]
        assert listed == names[:4]  # só os presentes, no máximo 4, na ordem do Quadro
        assert system.endswith(ctx.board_brief(board_store.load_board(journey.db, sid)))  # o Quadro continua no fim
        assert all(len(ctx.npc_sheet(n)) <= ctx.SHEET_CHARS + 200 for n in npc_store.list_npcs(journey.db))
        # Aduran: lista curta de todos e a ficha completa de quem é citado.
        await reply(provider, journey, "Aduran, quem é o Tavo?", channel=store.CHANNEL_OUT)
        aduran = system_of(provider.stream_calls[-1])
        assert ctx.ROSTER_HEADING in aduran and "- Ausente (ferreiro" in aduran
        mentioned = aduran[aduran.index(ctx.MENTIONED_HEADING):]
        assert "- Tavo (" in mentioned and "- Osvaldo (" not in mentioned
        assert ctx.CAST_HEADING not in aduran and ctx.BOARD_HEADING not in aduran
        await settle(journey, sid)


def test_ficha_no_prompt_respeita_o_orcamento():
    npc = {"name": "Osvaldo", "role": "estalajadeiro", "gender": "homem", "age": "maduro", "traits": ["calado"],
           "attitude": "neutra", **{f: "x" * 290 for f in npc_store.SHEET_FIELDS},
           "memories": [{"text": "y" * 150, "confidence": "viu"}]}
    text = ctx.npc_sheet(npc)
    assert text.startswith("- Osvaldo (estalajadeiro; homem, maduro; calado; atitude")
    assert len(text) <= ctx.SHEET_CHARS + 10 and "Voz: " in text


# ------------------------------------------------------------------ API do Diário
def test_api_diario(make):  # noqa: F811
    provider = FakeNarratorProvider(delay=0, reply="A figura de teste conta que o moinho queimou.", board_completions=[
        update(npc_memories=[memory("figura de teste", "Contou do moinho à personagem")],
               knowledge=[fact("Moinho", "Queimou no inverno", "ouviu dizer"), fact("Moinho", "Era do barão", "suspeita"),
                          fact("Estrada", "Está fechada")]),
    ])
    srv = make(provider)
    open_new_journey(srv)
    assert call(srv, "GET", "/journeys/current/npcs").json() == {"filter": "todos", "npcs": []}
    stream(srv, "/journeys/current/opening")
    scene = history(srv)["scene"]
    body = call(srv, "GET", "/journeys/current/npcs").json()
    assert len(body["npcs"]) == 2 and all(n["in_scene"] for n in body["npcs"])
    assert call(srv, "GET", "/journeys/current/npcs?filter=fora_da_cena").json()["npcs"] == []
    assert len(call(srv, "GET", "/journeys/current/npcs?filter=nesta_cena").json()["npcs"]) == 2
    r = call(srv, "GET", "/journeys/current/npcs?filter=outro")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "filtro_invalido"
    figure = next(n for n in body["npcs"] if n["alias"] == "figura de teste")
    assert figure["name"] is None and figure["name_found"] is None and figure["article"] in ("a", "o")
    assert figure["descriptor"] == "Uma figura de teste, perto da porta." and figure["new"] is True
    assert figure["home_place_id"] == scene["place_id"] and figure["home_place_name"] == scene["place_name"]
    # A ficha completa traz o segredo (a interface o esconde até revelar).
    ficha = call(srv, "GET", f"/journeys/current/npcs/{figure['id']}").json()["npc"]
    assert ficha["discovered"] == [] and ficha["peeked"] == [] and ficha["little_known"] is True
    assert "secret" in ficha and ficha["presence"]["name"] == figure["alias"] and ficha["name"] is None
    assert not any(k in ficha for k in ("vida", "vontade", "patamar", "attributes", "skills", "secret_revealed"))
    import time

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and not call(srv, "GET", "/journeys/current/knowledge").json()["subjects"]:
        time.sleep(0.02)
    knowledge = call(srv, "GET", "/journeys/current/knowledge").json()["subjects"]
    assert [(g["subject"], [i["text"] for i in g["items"]]) for g in knowledge] == [
        ("Moinho", ["Queimou no inverno", "Era do barão"]), ("Estrada", ["Está fechada"])]
    assert knowledge[0]["items"][0]["origin"] == "ouviu dizer" and knowledge[0]["items"][0]["scene_number"] == 1
    ficha = call(srv, "GET", f"/journeys/current/npcs/{figure['id']}").json()["npc"]
    assert [m["text"] for m in ficha["memories"]] == ["Contou do moinho à personagem"]
    assert ficha["memories"][0]["scene_number"] == 1
    # Correção do jogador: marca o campo.
    r = call(srv, "PATCH", f"/journeys/current/npcs/{figure['id']}", json={"wants": "Reconstruir o moinho",
                                                                         "attitude": "cordial"})
    assert r.status_code == 200 and set(r.json()["npc"]["corrected"]) == {"wants", "attitude"}
    r = call(srv, "PATCH", f"/journeys/current/npcs/{figure['id']}", json={"attitude": "amigo"})
    assert r.status_code == 422 and r.json()["detail"]["errors"][0]["field"] == "attitude"
    r = call(srv, "PATCH", f"/journeys/current/npcs/{figure['id']}", json={"name": "Outro"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "corpo_invalido"
    r = call(srv, "PATCH", f"/journeys/current/npcs/{figure['id']}", json={})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "nada_a_alterar"
    # Espiar e esconder de novo um bloco (só da interface: não é descoberta).
    r = call(srv, "POST", f"/journeys/current/npcs/{figure['id']}/peek", json={"block": "segredo", "peeked": True})
    assert r.status_code == 200 and r.json()["npc"]["peeked"] == ["segredo"] and r.json()["npc"]["discovered"] == []
    assert r.json()["npc"]["little_known"] is True
    for bad in ({"block": "segredo", "peeked": "sim"}, {"block": "stats", "peeked": True}):
        r = call(srv, "POST", f"/journeys/current/npcs/{figure['id']}/peek", json=bad)
        assert r.status_code == 422 and r.json()["detail"]["code"] == "valor_invalido"
    listed = call(srv, "GET", "/journeys/current/npcs").json()["npcs"]
    assert next(n for n in listed if n["id"] == figure["id"])["peeked"] == ["segredo"]
    assert call(srv, "POST", f"/journeys/current/npcs/{figure['id']}/peek",
                json={"block": "segredo", "peeked": False}).json()["npc"]["peeked"] == []
    assert call(srv, "POST", f"/journeys/current/npcs/{figure['id']}/secret", json={"revealed": True}).status_code in (
        404, 405)  # a rota antiga saiu
    for route in ("/journeys/current/npcs/999", "/journeys/current/npcs/abc"):
        r = call(srv, "GET", route)
        assert r.status_code == 404 and r.json()["detail"]["code"] == "npc_nao_encontrado"
    # Anotações: criar, editar, ligar a um NPC e apagar.
    r = call(srv, "POST", "/journeys/current/notes", json={"text": "Voltar ao moinho.\nLevar tocha."})
    assert r.status_code == 201
    note = r.json()["note"]
    assert note["text"] == "Voltar ao moinho.\nLevar tocha." and note["npc_id"] is None
    r = call(srv, "PATCH", f"/journeys/current/notes/{note['id']}", json={"npc_id": figure["id"]})
    assert r.status_code == 200 and r.json()["note"]["npc_id"] == figure["id"]
    assert call(srv, "GET", f"/journeys/current/npcs/{figure['id']}").json()["npc"]["notes"][0]["id"] == note["id"]
    assert call(srv, "POST", "/journeys/current/notes", json={"text": "  "}).status_code == 422
    assert call(srv, "POST", "/journeys/current/notes", json={"text": "x", "npc_id": 999}).status_code == 422
    assert len(call(srv, "GET", "/journeys/current/notes").json()["notes"]) == 1
    assert call(srv, "DELETE", f"/journeys/current/notes/{note['id']}").json() == {"deleted": note["id"]}
    r = call(srv, "DELETE", f"/journeys/current/notes/{note['id']}")
    assert r.status_code == 404 and r.json()["detail"]["code"] == "anotacao_nao_encontrada"
    # Fora de Cena, ninguém está "nesta Cena".
    assert call(srv, "POST", "/journeys/current/scene/close").status_code == 200
    assert call(srv, "GET", "/journeys/current/npcs?filter=nesta_cena").json()["npcs"] == []
    assert len(call(srv, "GET", "/journeys/current/npcs?filter=fora_da_cena").json()["npcs"]) == 2


# ------------------------------------------------------------------ cenário roteirizado
async def test_cenario_osvaldo_volta_na_mesma_estalagem_com_a_memoria(env):  # noqa: F811
    """Osvaldo nasce no elenco da estalagem, revela algo (memória), a Cena encerra e, numa nova Cena na mesma
    estalagem, ele volta no elenco com a memória no prompt."""
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        provider = FakeNarratorProvider(delay=0, reply="Você acorda na estrada.")
        await opening(provider, journey)
        await settle(journey, store.open_scene(journey.db)["id"])
        await close(provider, journey)
        propose(journey, participants=["Osvaldo"],
                new_place=engine.NewPlace("Estalagem do Corvo", "estalagem", "Uma estalagem velha."))
        provider.reply = 'Osvaldo enxuga um copo. "Vi a carta que você escondeu", diz ele.'
        provider.board_completions.append(update(
            present=[person("Osvaldo", posture="atrás do balcão")],
            npc_memories=[memory("Osvaldo", "Viu a personagem esconder uma carta")],
            knowledge=[fact("Carta", "Osvaldo sabe da carta")],
        ))
        events = await accept(provider, journey)
        first = events[-1][1]["scene"]
        await settle(journey, first["id"])
        osvaldo = npc_store.find_by_name(journey.db, "Osvaldo")
        assert osvaldo["home_place_id"] == first["place_id"] and osvaldo["origin_scene_id"] == first["id"]
        assert osvaldo["role"] in T.ROLES_BY_PLACE_TYPE["estalagem"] or osvaldo["sheet_source"] == "agente"
        cast_first = [p["name"] for p in board_store.load_board(journey.db, first["id"])["present"][1:]]
        assert cast_first[0] == "Osvaldo" and len(cast_first) == 2
        assert [m["text"] for m in npc_store.memories(journey.db, int(osvaldo["id"]))] == [
            "Viu a personagem esconder uma carta"]
        await close(provider, journey)
        # Nova Cena na mesma estalagem, sem participantes: o elenco reaproveita quem é de lá.
        propose(journey, place_id=first["place_id"])
        provider.reply = "A estalagem está quieta."
        events = await accept(provider, journey)
        second = events[-1][1]["scene"]
        opening_system = system_of(provider.stream_calls[-1])
        assert "- Osvaldo (" in opening_system and "Viu a personagem esconder uma carta (viu)" in opening_system
        board = board_store.load_board(journey.db, second["id"])
        assert {p["name"] for p in board["present"][1:]} == set(cast_first)
        assert len(npc_store.list_npcs(journey.db)) == 4  # 2 da Cena inicial + 2 da estalagem; nenhum novo
        await settle(journey, second["id"])
        await reply(provider, journey, "Pergunto ao Osvaldo pela carta.")
        system = system_of(provider.stream_calls[-1])
        assert "Viu a personagem esconder uma carta" in system[system.index(ctx.CAST_HEADING):]
        assert npc_store.find_by_name(journey.db, "Osvaldo")["last_seen_scene_id"] == second["id"]
        await settle(journey, second["id"])


# ------------------------------------------------------------------ ajustes aprovados (A, B e C)
async def test_improvisado_so_ganha_ficha_do_criador_na_troca_de_cena(env):  # noqa: F811
    """ADR-080, item 4: durante a Cena, por turno, só o extrator roda além do Narrador; o improvisado
    fica com a ficha por tabela e o Criador a escreve no encerramento da Cena."""
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey, participants=())["id"]
        provider = FakeNarratorProvider(delay=0, reply="Uma lavradora chamada Ilka entra.", board_completions=[
            update(new_npcs=[{"name": "Ilka", "role": "lavrador", "gender": "mulher"}]),
            update(npc_memories=[memory("Ilka", "Viu a personagem pagar")]),
        ])
        for turn, text in enumerate(("Olho para a porta.", "Cumprimento Ilka.", "Espero."), start=1):
            await reply(provider, journey, text)
            await settle(journey, sid)
            assert len(provider.board_calls) == turn and provider.npc_calls == []  # só o extrator no turno
        ilka = npc_store.find_by_name(journey.db, "Ilka")
        assert ilka["gender"] == "mulher" and ilka["role"] == "lavradora"  # gênero do texto; papel concordando
        assert ilka["sheet_pending"] and ilka["sheet_source"] == "tabela" and ilka["wants"] in T.WANTS
        await close(provider, journey)
        await settle(journey)
        assert len(provider.npc_calls) == 1 and "Nome: Ilka" in provider.npc_calls[0][1]["content"]
        ilka = npc_store.find_by_name(journey.db, "Ilka")
        assert ilka["sheet_source"] == "agente" and not ilka["sheet_pending"]
        assert len(provider.board_calls) == 3  # o encerramento não chamou o extrator


async def test_extrator_tem_no_maximo_uma_nova_tentativa(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        provider = FakeNarratorProvider(delay=0, reply="Resposta.", board_completions=["lixo", "lixo", update()])
        await reply(provider, journey)
        await settle(journey, sid)
        assert board_service.BOARD_RETRIES == 1 and len(provider.board_calls) == 2
        assert board_store.load_board(journey.db, sid)["revision"] == 0  # recusadas: o Quadro fica


def test_genero_e_concordancia_do_papel():
    assert cast_engine.role_for_gender("lavrador", "mulher") == "lavradora"
    assert cast_engine.role_for_gender("curandeira", "homem") == "curandeiro"
    assert cast_engine.role_for_gender("Ancião da vila", "mulher") == "anciã da vila"
    assert cast_engine.role_for_gender("escriba", "mulher") == "escriba"  # sem par: fica
    assert cast_engine.role_for_gender("ferreiro", "homem") == "ferreiro"
    assert cast_engine.base_role("estalajadeira") == "estalajadeiro" and cast_engine.base_role("tecelã") == "tecelã"
    assert all(m in T.ALL_ROLES or m in {"curandeiro", "tecelão", "coletor de ervas", "cozinheiro"}
               for m in T.ROLE_FEMININE_FORMS)  # os pares são de papéis das tabelas
    fixed = cast_engine.draw_npc(random.Random(3), used_names=set(), place_type=None, name="Ilka",
                                 role="cozinheira", gender="homem")
    assert fixed.gender == "homem" and fixed.role == "cozinheiro"  # o texto vence o papel no feminino
    for seed in range(200):  # no sorteio (reserva por tabela), o papel concorda com o gênero sorteado
        npc = cast_engine.draw_npc(random.Random(seed), used_names=set(), place_type="vila")
        assert npc.role == cast_engine.role_for_gender(npc.role, npc.gender)
        assert cast_engine.base_role(npc.role) in T.ROLES_BY_PLACE_TYPE["vila"]
        if npc.gender == "mulher" and cast_engine.base_role(npc.role) == "lavrador":
            assert npc.role == "lavradora"


async def test_improvisado_sem_genero_no_texto_usa_o_sorteio_no_perfil_leve(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey, participants=())["id"]
        provider = FakeNarratorProvider(delay=0, reply="Tavo, o pescador, acena.", board_completions=[
            update(new_npcs=[{"name": "Tavo", "role": "pescador", "gender": ""}]),
        ])
        plan = await asyncio.to_thread(narration.prepare_reply, journey, "Olho.", None)
        [e async for e in narration.run_reply(provider, journey, plan, asyncio.Event(), agents_profile=LEVE)]
        await settle(journey, sid)
        tavo = npc_store.find_by_name(journey.db, "Tavo")
        assert tavo["gender"] in T.GENDERS and tavo["role"] == cast_engine.role_for_gender("pescador", tavo["gender"])
        assert not tavo["sheet_pending"]
        await close(provider, journey)
        await settle(journey)
        assert provider.npc_calls == []  # leve: o improvisado nasce sem ficha pendente; nada para o Criador


# ------------------------------------------------------------------ rodada 2: descoberta por blocos
def discovery(name: str, block: str) -> dict:
    return {"name": name, "block": block}


def test_extrator_valida_descobertas():
    new = plan_for().parse(update(
        new_npcs=[{"name": "Ilka", "role": "viajante"}],
        discoveries=[discovery("osvaldo", "motivacoes"), discovery("Osvaldo", "motivacoes"), discovery("Ilka", "segredo")],
    ))
    assert new["records"]["discoveries"] == [discovery("Osvaldo", "motivacoes"), discovery("Ilka", "segredo")]
    assert "discoveries" in plan_for().messages[0]["content"] and "Na dúvida, não marque" in plan_for().messages[0]["content"]
    for changes, reason in (
        ({"discoveries": [discovery("Gorvak", "segredo")]}, "não é um NPC registrado"),
        ({"discoveries": [discovery(PLAYER, "segredo")]}, "personagem do jogador"),
        ({"discoveries": [discovery("Osvaldo", "stats")]}, "deve ser um de"),
        ({"discoveries": [discovery("Osvaldo", b) for b in ("segredo", "motivacoes", "personalidade", "segredo")]},
         "mais de 3"),
        ({"discoveries": [{"name": "Osvaldo"}]}, "exatamente as chaves"),
    ):
        with pytest.raises(InvalidProposal) as err:
            plan_for().parse(update(**changes))
        assert reason in str(err.value)


async def test_descobertas_gravadas_ignoradas_se_repetidas_e_desfeitas_ao_regenerar(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        osvaldo = add_npc(journey, "Osvaldo", role="estalajadeiro")
        sid = open_scene(journey, participants=("Osvaldo",))["id"]
        provider = FakeNarratorProvider(delay=0, reply="Osvaldo confessa que deve ao barão.", board_completions=[
            update(discoveries=[discovery("Osvaldo", "segredo")]),
            update(discoveries=[discovery("Osvaldo", "segredo"), discovery("Osvaldo", "motivacoes")]),
            update(discoveries=[discovery("Osvaldo", "personalidade")]),
        ])
        await reply(provider, journey, "Pergunto da dívida.")
        await settle(journey, sid)
        first = npc_store.discoveries(journey.db, osvaldo)
        assert list(first) == ["segredo"] and first["segredo"]["scene_id"] == sid
        await reply(provider, journey, "E o que você quer?")
        await settle(journey, sid)
        found = npc_store.discoveries(journey.db, osvaldo)
        assert found["segredo"] == first["segredo"] and set(found) == {"segredo", "motivacoes"}  # repetida: ignorada
        # Regenerar a última resposta: a descoberta dela some; a da anterior fica.
        provider.reply = "Osvaldo ri alto e muda de assunto."
        plan = narration.prepare_redo(journey, store.CHANNEL_SCENE, continuing=False)
        [e async for e in narration.run_regenerate(provider, journey, plan, asyncio.Event())]
        await settle(journey, sid)
        assert set(npc_store.discoveries(journey.db, osvaldo)) == {"segredo", "personalidade"}
        view = npc_service.npc_view(journey, osvaldo)["npc"]
        assert [d["block"] for d in view["discovered"]] == ["personalidade", "segredo"]
        assert view["discovered"][0]["scene_number"] == 1 and view["little_known"] is False


async def test_prompt_diz_os_blocos_que_a_personagem_nao_conhece(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        osvaldo = add_npc(journey, "Osvaldo")
        with journey.db.transaction() as tx:
            npc_store.add_discovery(tx, osvaldo, "motivacoes", scene_id=None, message_id=None, now="t")
            npc_store.set_peek(tx, osvaldo, "segredo", True, "t")  # espiar não conta como descoberta
        sid = open_scene(journey, participants=("Osvaldo",))["id"]
        provider = FakeNarratorProvider(delay=0, reply="Resposta.")
        await reply(provider, journey, "Olho para o Osvaldo.")
        system = system_of(provider.stream_calls[-1])
        line = f"{ctx.UNKNOWN_LABEL}: a personalidade, o segredo"
        assert line in system[system.index(ctx.CAST_HEADING):]
        # O Aduran não muda: ficha do citado sem a linha.
        await reply(provider, journey, "Aduran, quem é o Osvaldo?", channel=store.CHANNEL_OUT)
        aduran = system_of(provider.stream_calls[-1])
        assert "- Osvaldo (" in aduran and ctx.UNKNOWN_LABEL not in aduran
        await settle(journey, sid)


def test_jornada_em_0009_migra_o_segredo_revelado_para_espiado(env, monkeypatch):  # noqa: F811
    import shutil

    from henduran.db import migrations as mig_mod

    paths, _, journeys = env
    original = mig_mod.MIGRATIONS_ROOT
    upto9 = paths.root.parent / "sets9"
    shutil.copytree(original, upto9, ignore=shutil.ignore_patterns("__pycache__"))
    for later in (upto9 / "journey").glob("*.sql"):
        if int(later.name[:4]) >= 10:
            later.unlink()
    monkeypatch.setattr(mig_mod, "MIGRATIONS_ROOT", upto9)
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        for name, revealed in (("Osvaldo", 1), ("Brina", 0)):
            journey.db.execute(
                "INSERT INTO npcs (name, name_key, role, gender, age, origin, secret_revealed, created_at, updated_at) "
                "VALUES (?, ?, 'x', 'homem', 'adulto', 'elenco', ?, 't', 't')", (name, name.casefold(), revealed))
    monkeypatch.setattr(mig_mod, "MIGRATIONS_ROOT", original)
    with journeys.open_journey(summary.id) as journey:
        assert journey.db.query_one("SELECT MAX(version) FROM schema_migrations")[0] == mig_mod.latest_version("journey")
        osvaldo = npc_store.find_by_name(journey.db, "Osvaldo")
        brina = npc_store.find_by_name(journey.db, "Brina")
        assert npc_store.peeks(journey.db, int(osvaldo["id"])) == ["segredo"]
        assert npc_store.peeks(journey.db, int(brina["id"])) == []
        assert npc_store.discoveries(journey.db, int(osvaldo["id"])) == {}  # espiar não é descobrir
        bad = [
            f"INSERT INTO npc_discoveries (npc_id, block, created_at) VALUES ({osvaldo['id']}, 'stats', 't')",
            f"INSERT INTO npc_peeks (npc_id, block, created_at) VALUES ({osvaldo['id']}, 'segredo', 't')",  # repetido
        ]
        for sql in bad:
            with pytest.raises(sqlite3.IntegrityError):
                journey.db.execute(sql)
