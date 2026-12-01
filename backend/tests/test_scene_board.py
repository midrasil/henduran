"""Quadro da Cena (ADR-078, fatia 1): migração journey/0008, armazenamento, extrator, contexto e API.

O extrator roda em segundo plano depois de cada resposta concluída do Narrador da Cena; os
testes de integração chamam o serviço direto (``run_reply``, ``run_regenerate``,
``run_continue``) e esperam a atualização com ``wait_pending`` (e o Criador de NPCs com ``wait_idle``). O provedor falso tem uma fila
própria para o extrator (``board_completions``) e registra os pedidos em ``board_calls``.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sqlite3
import time

import pytest

from henduran.db import migrations as mig_mod
from henduran.narrative import board as board_engine
from henduran.narrative import context as ctx
from henduran.narrative import scene as engine
from henduran.narrative.scene import InvalidProposal
from henduran.providers.base import ProviderUnavailable
from henduran.providers.fake import FakeNarratorProvider
from henduran.services import narration
from henduran.services import npcs as npc_service
from henduran.services import scene_board as board_service
from henduran.services.fill import run_fill
from henduran.storage import npcs as npc_store
from henduran.storage import scene_board as board_store
from henduran.storage import scenes as store

from .test_api_narration import _no_journey_left_open, call, history, make, open_new_journey, stream  # noqa: F401
from .test_narrative import create, env  # noqa: F401

PLAYER = "Ilsa Corvalho"  # tests/drafts.py


def update(**changes) -> str:
    """Resposta do extrator: nada muda, exceto ``changes``."""
    data = {"place": "", "moment": "", "weather": "", "present": [], "left": [], "new_threads": [],
            "resolved_threads": [], "new_npcs": [], "npc_memories": [], "knowledge": [], "discoveries": [],
            "names_found": []}
    data.update(changes)
    return json.dumps(data, ensure_ascii=False)


def person(name: str, posture: str = "", position: str = "", holding: str = "", mood: str = "") -> dict:
    return {"name": name, "posture": posture, "position": position, "holding": holding, "mood": mood}


def by_name(board: dict) -> dict:
    return {p["name"]: p for p in board["present"]}


def open_scene(journey, participants=("Bruna",)) -> dict:
    scene, _ = engine.open_scene_with_opening(
        journey.db,
        proposal=engine.SceneProposal("Uma conversa na estalagem.", tuple(participants), "Estalagem"),
        place_id="lugar-1",
        day_period="tarde",
        opening_tone="chegada",
        narration="Você entra na estalagem.",
        place_name="Estalagem do Corvo",
    )
    return scene


async def reply(provider, journey, text: str = "Olho em volta.", channel=None, cancel=None) -> list:
    plan = await asyncio.to_thread(narration.prepare_reply, journey, text, channel)
    return [e async for e in narration.run_reply(provider, journey, plan, cancel or asyncio.Event())]


async def settle(journey, scene_id: int) -> None:
    assert await board_service.wait_pending(journey, scene_id, timeout=10)
    assert await npc_service.wait_idle(journey, timeout=10)
    assert await board_service.wait_pending(journey, scene_id, timeout=10)


def system_of(messages) -> str:
    assert messages[0]["role"] == "system"
    return messages[0]["content"]


# ------------------------------------------------------------------ migração e armazenamento
def test_banco_novo_tem_o_quadro_e_restricoes(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        tables = {r[0] for r in journey.db.query_all("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert {"scene_board", "scene_presence", "scene_threads", "scene_board_undo"} <= tables
        scene = open_scene(journey)
        sid = scene["id"]
        bad = [
            f"INSERT INTO scene_presence (scene_id, name, corrected) VALUES ({sid}, 'X', 2)",
            f"INSERT INTO scene_presence (scene_id, name) VALUES ({sid}, '')",
            f"INSERT INTO scene_presence (scene_id, name, posture) VALUES ({sid}, 'Y', '{'a' * 81}')",
            f"INSERT INTO scene_presence (scene_id, name) VALUES ({sid}, 'Bruna')",  # UNIQUE (scene_id, name)
            f"INSERT INTO scene_presence (scene_id, name, is_player) VALUES ({sid}, 'Outro', 1)",  # um jogador
            f"INSERT INTO scene_threads (scene_id, text, status) VALUES ({sid}, 'fio', 'talvez')",
            f"INSERT INTO scene_threads (scene_id, text) VALUES ({sid}, '{'a' * 201}')",
            f"INSERT INTO scene_board_undo (scene_id, message_id, data, created_at) VALUES ({sid}, 1, 'x', 't')",
            f"INSERT INTO scene_board_undo (scene_id, message_id, data, created_at) VALUES ({sid}, 1, '[]', 't')",
            f"UPDATE scene_board SET place = '{'a' * 201}' WHERE scene_id = {sid}",
            "INSERT INTO scene_presence (scene_id, name) VALUES (999, 'Z')",  # sem Quadro
        ]
        for sql in bad:
            with pytest.raises(sqlite3.IntegrityError):
                journey.db.execute(sql)


def test_quadro_inicial_ao_abrir_a_cena(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        scene = open_scene(journey, participants=("Bruna", "bruna", PLAYER, "Um guarda"))
        board = board_store.load_board(journey.db, scene["id"])
        assert board["place"] == "Estalagem do Corvo" and board["moment"] == "Tarde" and board["weather"] == ""
        assert board["message_id"] is None and board["revision"] == 0 and board["threads"] == []
        assert [(p["name"], p["is_player"]) for p in board["present"]] == [
            (PLAYER, True), ("Bruna", False), ("guarda", False)  # texto descritivo: o identificador
        ]
        assert all(p[f] == "" and not p["corrected"] for p in board["present"] for f in board_store.STATE_FIELDS)
        public = board_store.public_board(board)
        assert public["provenance"] == "narrada"
        assert not any(k in json.dumps(public) for k in ("vida", "vontade", "dano"))


def test_gravar_ler_e_desfazer(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        board = board_store.load_board(journey.db, sid)
        state = {**board, "weather": "chuva fina",
                 "threads": [{"id": None, "text": "Quem deixou a carta?", "status": "aberto", "corrected": False}]}
        with journey.db.transaction() as tx:
            assert board_store.write_board(tx, sid, state, now="t1") == 1
        saved = board_store.load_board(journey.db, sid)
        [thread] = saved["threads"]
        assert saved["weather"] == "chuva fina" and saved["revision"] == 1 and thread["status"] == "aberto"
        with journey.db.transaction() as tx:
            board_store.write_board(tx, sid, saved, now="t2")
            board_store.save_undo(tx, sid, 1, board_store.snapshot(board), now="t2")
        again = board_store.load_board(journey.db, sid)
        assert again["threads"][0]["id"] == thread["id"]  # o id do fio se mantém
        undo = board_store.load_undo(journey.db, sid)
        assert undo["message_id"] == 1 and undo["data"]["weather"] == "" and undo["data"]["threads"] == []


def test_jornada_em_0007_com_cena_aberta_migra_para_0008(env, monkeypatch):  # noqa: F811
    paths, _, journeys = env
    original = mig_mod.MIGRATIONS_ROOT
    upto7 = paths.root.parent / "sets"
    shutil.copytree(original, upto7, ignore=shutil.ignore_patterns("__pycache__"))
    for later in (upto7 / "journey").glob("*.sql"):
        if int(later.name[:4]) >= 8:
            later.unlink()
    monkeypatch.setattr(mig_mod, "MIGRATIONS_ROOT", upto7)
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        with journey.db.transaction() as tx:
            sid = store.insert_scene(tx, place_id="lugar-1", day_period="noite", motive="m", participants=["Bruna"],
                                     opening_tone=None, now="t")
            store.insert_message(tx, channel="cena", scene_id=sid, role="narrador", content="Abre.",
                                 status="concluida", now="t")
    monkeypatch.setattr(mig_mod, "MIGRATIONS_ROOT", original)
    with journeys.open_journey(summary.id) as journey:
        assert journey.db.query_one("SELECT MAX(version) FROM schema_migrations")[0] == mig_mod.latest_version("journey")
        scene = store.open_scene(journey.db)
        assert board_store.load_board(journey.db, sid) is None
        # Sem Quadro gravado: o serviço usa o inicial (sem gravar), com o lugar do Mundo.
        board = board_service.current_board(journey, scene)
        assert [p["name"] for p in board["present"]] == [PLAYER, "Bruna"] and board["moment"] == "Noite"
        assert board["place"] == (engine.place_names(journey.world_content()).get("lugar-1") or "")
        view = board_service.board_view(journey)
        assert view["scene_id"] == sid and view["board"]["present"][1]["name"] == "Bruna"
        assert board_store.load_board(journey.db, sid) is None


# ------------------------------------------------------------------ validação do extrator
def board_fixture() -> dict:
    board = board_store.initial_board(scene_id=1, player_name=PLAYER, participants=["Bruna"], place="Estalagem",
                                      moment="Tarde")
    board["threads"] = [
        {"id": 7, "text": "Quem deixou a carta?", "status": "aberto", "corrected": False},
        {"id": 8, "text": "O preço do quarto", "status": "aberto", "corrected": True},
    ]
    return board


def plan_for(board=None, reply_text="Bruna se levanta. Um homem chamado Tavo entra.", **kw):
    return board_engine.prepare(
        board=board or board_fixture(), player_text="Olho em volta.", reply_text=reply_text,
        player_name=PLAYER, participants=["Bruna"], **kw,
    )


def test_extrator_aplica_mudancas_validas():
    plan = plan_for()
    assert plan.kind == "board" and plan.schema["title"] == "quadro_da_cena"
    user = plan.messages[1]["content"]
    assert "[7] Quem deixou a carta?" in user and "Bruna se levanta" in user and "Olho em volta." in user
    new = plan.parse(update(
        weather="abafado",
        present=[person("Bruna", posture="de pé", mood="desconfiada"), person("tavo", position="na porta"),
                 person(PLAYER, posture="sentada")],
        new_threads=["O que Tavo quer?", "quem deixou a carta?"],  # o segundo repete um fio aberto
        resolved_threads=[7],
    ))
    people = by_name(new)
    assert people["Bruna"]["posture"] == "de pé" and people["Bruna"]["mood"] == "desconfiada"
    assert people["tavo"]["position"] == "na porta" and not people["tavo"]["is_player"]
    assert people[PLAYER]["posture"] == "sentada" and people[PLAYER]["is_player"]
    assert new["weather"] == "abafado" and new["place"] == "Estalagem" and new["moment"] == "Tarde"
    assert [(t["text"], t["status"]) for t in new["threads"]] == [
        ("Quem deixou a carta?", "resolvido"), ("O preço do quarto", "aberto"), ("O que Tavo quer?", "aberto"),
    ]
    # Texto vazio mantém; quem saiu sai (o jogador nunca).
    later = board_engine.prepare(board=new, player_text=None, reply_text="Tavo vai embora.", player_name=PLAYER,
                                 participants=["Bruna"]).parse(
        update(present=[person("Bruna", position="no balcão")], left=["Tavo", PLAYER]))
    people = by_name(later)
    assert set(people) == {PLAYER, "Bruna"} and people["Bruna"]["posture"] == "de pé"


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        ("lixo", "JSON"),
        ("[]", "objeto"),
        ('{"place": ""}', "Faltam"),
        (update(present=[person("Gorvak", posture="de pé")]), "não invente pessoas"),
        (update(present=[person("Tav", posture="de pé")]), "não invente pessoas"),  # só parte de "Tavo"
        (update(present=[person("Bruna", posture="x" * 81)]), "passa de 80"),
        (update(place="x" * 201), "passa de 200"),
        (update(present=[{"name": "Bruna", "posture": "de pé"}]), "exatamente as chaves"),
        (update(present=[person("Bruna"), person("bruna")]), "duas vezes"),
        (update(present=[person("Bruna")], left=["Bruna"]), "ao mesmo tempo"),
        (update(new_threads=["a", "b", "c", "d"]), "mais de 3"),
        (update(new_threads=["x" * 201]), "passa de 200"),
        (update(resolved_threads=[99]), "fios em aberto"),
        (update(resolved_threads=["7"]), "número"),
        (update(present=[person("Bruna", holding=5)]), "texto"),
    ],
)
def test_extrator_recusa_respostas_invalidas(raw, reason):
    with pytest.raises(InvalidProposal) as err:
        plan_for().parse(raw)
    assert reason in str(err.value)


def test_extrator_respeita_limites_do_quadro():
    board = board_fixture()
    board["threads"] = [{"id": i, "text": f"fio {i}", "status": "aberto", "corrected": False} for i in range(1, 8)]
    with pytest.raises(InvalidProposal) as err:
        plan_for(board).parse(update(new_threads=["novo 1", "novo 2"]))
    assert "mais de 8 fios" in str(err.value)
    plan_for(board).parse(update(new_threads=["novo 1", "novo 2"], resolved_threads=[1]))  # resolvendo um, cabe
    crowd = [f"Pessoa{i}" for i in range(11)]
    with pytest.raises(InvalidProposal) as err:
        plan_for(reply_text=" ".join(crowd)).parse(update(present=[person(n) for n in crowd]))
    assert "mais de 12 pessoas" in str(err.value)


def test_linha_corrigida_pelo_jogador_nunca_muda():
    board = board_fixture()
    bruna = by_name(board)["Bruna"]
    bruna.update(posture="sentada", corrected=True)
    new = plan_for(board).parse(update(present=[person("Bruna", posture="de pé")], resolved_threads=[8]))
    assert by_name(new)["Bruna"] == bruna  # a proposta sobre a linha corrigida é ignorada
    assert [t["status"] for t in new["threads"]] == ["aberto", "aberto"]  # o fio corrigido não é resolvido
    gone = plan_for(board).parse(update(left=["Bruna"]))
    assert "Bruna" in by_name(gone)


async def test_resposta_invalida_volta_ao_modelo_com_o_motivo():
    provider = FakeNarratorProvider(delay=0, board_completions=[
        update(present=[person("Gorvak", posture="de pé")]), update(present=[person("Bruna", posture="de pé")]),
    ])
    result = await run_fill(provider, plan_for(), asyncio.Event())
    assert by_name(result)["Bruna"]["posture"] == "de pé"
    assert len(provider.board_calls) == 2 and provider.complete_calls == []
    assert "não invente pessoas" in provider.board_calls[1][-1]["content"]


# ------------------------------------------------------------------ contexto
def test_board_brief_e_contextos():
    world = {"name": "M", "places": []}
    board = board_fixture()
    by_name(board)[PLAYER]["posture"] = "de pé"
    brief = ctx.board_brief(board)
    assert brief.startswith(ctx.BOARD_HEADING) and ctx.BOARD_RULE in brief
    assert f"- {PLAYER} (personagem do jogador): postura: de pé" in brief and "- Bruna" in brief
    assert "Quem deixou a carta?" in brief and "[7]" not in brief
    scene = {"id": 1, "place_id": "x", "day_period": "tarde", "motive": "m", "participants": []}
    out = ctx.chat_context(world=world, character=None, day_period="tarde", scene=scene, history=[], board=board)
    assert system_of(out).endswith(brief)  # no fim do bloco de sistema
    aduran = ctx.chat_context(world=world, character=None, day_period="tarde", scene=None, history=[], board=board,
                              scene_reference=scene)
    assert ctx.BOARD_HEADING not in system_of(aduran)
    assert ctx.board_brief(None) is None


# ------------------------------------------------------------------ integração com o serviço
async def test_quadro_atualizado_depois_da_resposta_e_no_contexto_da_proxima(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        provider = FakeNarratorProvider(delay=0, reply="Bruna se levanta e pega a caneca.", board_completions=[
            update(present=[person("Bruna", posture="de pé", holding="uma caneca")], new_threads=["O que Bruna quer?"]),
        ])
        events = await reply(provider, journey)
        assert events[-1][0] == "done" and events[-1][1]["reason"] == "completed"
        message = events[-1][1]["message"]
        await settle(journey, sid)
        board = board_store.load_board(journey.db, sid)
        assert by_name(board)["Bruna"]["posture"] == "de pé" and board["message_id"] == message["id"]
        assert board_store.load_undo(journey.db, sid)["message_id"] == message["id"]
        [call_] = provider.board_calls
        assert "Olho em volta." in call_[1]["content"] and "Bruna se levanta" in call_[1]["content"]
        await reply(provider, journey, "Pergunto o que ela quer.")
        system = system_of(provider.stream_calls[-1])
        assert system.endswith(ctx.board_brief(board_store.load_board(journey.db, sid)) or "")
        assert "- Bruna: postura: de pé; segura: uma caneca" in system and "O que Bruna quer?" in system


async def test_falha_do_extrator_nao_afeta_a_resposta(env, caplog):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)

    class Unavailable(FakeNarratorProvider):
        async def complete(self, messages, *, json_schema=None):
            if (json_schema or {}).get("title") == board_engine.SCHEMA_TITLE:
                raise ProviderUnavailable("O modelo ainda está carregando.", "engine_not_ready")
            return await super().complete(messages, json_schema=json_schema)

    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        before = board_store.load_board(journey.db, sid)
        for provider in (
            FakeNarratorProvider(delay=0, reply="Resposta.", board_completions=["lixo"] * 3),
            Unavailable(delay=0, reply="Resposta."),
        ):
            events = await reply(provider, journey)
            assert events[-1][1]["reason"] == "completed" and events[-1][1]["message"]["content"] == "Resposta."
            await settle(journey, sid)
            assert board_store.load_board(journey.db, sid) == before
        assert "Quadro da Cena" in caplog.text and "mantido" in caplog.text


async def test_contexto_do_aduran_e_da_abertura_sem_quadro(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        provider = FakeNarratorProvider(delay=0, reply="Uma dúvida respondida.")
        await reply(provider, journey, "Quanto custa um quarto?", channel=store.CHANNEL_OUT)
        await settle(journey, sid)
        assert ctx.BOARD_HEADING not in system_of(provider.stream_calls[-1])
        assert provider.board_calls == []  # a conversa com o Aduran não atualiza o Quadro
        plan = narration.prepare_redo(journey, store.CHANNEL_SCENE, continuing=False)
        assert plan.opening
        assert ctx.BOARD_HEADING not in system_of(narration.redo_context(journey, plan))
        await reply(provider, journey, "Olho.")
        assert ctx.BOARD_HEADING in system_of(provider.stream_calls[-1])


async def test_resposta_cancelada_nao_atualiza(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        provider = FakeNarratorProvider(delay=0.05, reply="uma resposta longa que será cortada no meio")
        cancel = asyncio.Event()
        plan = await asyncio.to_thread(narration.prepare_reply, journey, "Olho.", None)
        events = []
        async for event in narration.run_reply(provider, journey, plan, cancel):
            events.append(event)
            if event[0] == "token":
                cancel.set()
        assert events[-1][1]["reason"] == "cancelled" and events[-1][1]["message"]["status"] == "cancelada"
        await settle(journey, sid)
        assert provider.board_calls == [] and board_store.load_board(journey.db, sid)["revision"] == 0


async def test_regenerar_restaura_e_recalcula(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        provider = FakeNarratorProvider(delay=0, reply="Bruna senta.", board_completions=[
            update(present=[person("Bruna", posture="sentada")], new_threads=["Fio da primeira resposta"]),
            update(present=[person("Bruna", posture="de pé")]),
        ])
        await reply(provider, journey)
        await settle(journey, sid)
        target = store.last_message(journey.db, store.CHANNEL_SCENE, sid)
        assert by_name(board_store.load_board(journey.db, sid))["Bruna"]["posture"] == "sentada"
        # O contexto da regeneração usa o Quadro de antes da resposta refeita.
        provider.reply = "Bruna se levanta."
        plan = narration.prepare_redo(journey, store.CHANNEL_SCENE, continuing=False)
        events = [e async for e in narration.run_regenerate(provider, journey, plan, asyncio.Event())]
        assert events[-1][1]["replaced"] is True and events[-1][1]["message"]["id"] == target["id"]
        system = system_of(provider.stream_calls[-1])
        assert "sentada" not in system and "Fio da primeira resposta" not in system
        await settle(journey, sid)
        board = board_store.load_board(journey.db, sid)
        assert by_name(board)["Bruna"]["posture"] == "de pé" and board["threads"] == []
        assert len(provider.board_calls) == 2 and "Bruna se levanta." in provider.board_calls[1][1]["content"]
        assert "sentada" not in provider.board_calls[1][1]["content"]  # o extrator parte do Quadro restaurado
        # Regenerar e cancelar com texto: a resposta cancelada não atualiza, e o Quadro volta ao de antes dela.
        provider.reply, provider._delay = "palavra " * 50, 0.02
        cancel = asyncio.Event()
        plan = narration.prepare_redo(journey, store.CHANNEL_SCENE, continuing=False)
        async for name, _ in narration.run_regenerate(provider, journey, plan, cancel):
            if name == "token":
                cancel.set()
        await settle(journey, sid)
        assert by_name(board_store.load_board(journey.db, sid))["Bruna"]["posture"] == ""
        assert len(provider.board_calls) == 2


async def test_continuar_atualiza_como_resposta_nova(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        provider = FakeNarratorProvider(delay=0, reply="Bruna", board_completions=[
            update(),
            update(present=[person("Bruna", posture="ajoelhada")]),
        ])
        await reply(provider, journey)
        await settle(journey, sid)
        target = store.last_message(journey.db, store.CHANNEL_SCENE, sid)
        provider.reply = "se ajoelha."
        plan = narration.prepare_redo(journey, store.CHANNEL_SCENE, continuing=True)
        events = [e async for e in narration.run_continue(provider, journey, plan, asyncio.Event())]
        assert events[-1][1]["message"]["content"] == "Bruna se ajoelha."
        await settle(journey, sid)
        assert "Bruna se ajoelha." in provider.board_calls[-1][1]["content"]
        board = board_store.load_board(journey.db, sid)
        assert by_name(board)["Bruna"]["posture"] == "ajoelhada"
        undo = board_store.load_undo(journey.db, sid)  # o desfazer guarda o Quadro de antes da resposta
        assert undo["message_id"] == target["id"] and undo["data"]["message_id"] is None


async def test_proxima_mensagem_cancela_a_atualizacao_e_ela_e_refeita(env):  # noqa: F811
    """ADR-080: a próxima mensagem cancela a atualização pendente (nada dela é gravado) e a próxima
    atualização cobre a resposta que ficou sem atualização."""
    _, _, journeys = env
    _, summary = create(journeys)
    release = asyncio.Event()
    order: list[str] = []

    class Slow(FakeNarratorProvider):
        async def complete(self, messages, *, json_schema=None):
            if (json_schema or {}).get("title") == board_engine.SCHEMA_TITLE and not release.is_set():
                order.append("inicio")
                await release.wait()
                order.append("fim")  # nunca chega: a tarefa é cancelada antes
            return await super().complete(messages, json_schema=json_schema)

    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        provider = Slow(delay=0, reply="Bruna se levanta.", board_completions=[
            update(present=[person("Bruna", posture="de pé")]),  # seria a da 1ª resposta (cancelada)
        ])
        await reply(provider, journey, "Olho para Bruna.")
        await asyncio.sleep(0.05)
        assert order == ["inicio"]
        first = store.last_message(journey.db, store.CHANNEL_SCENE, sid)
        started = time.monotonic()
        provider.reply = "Ela pega a caneca."
        events = await reply(provider, journey, "Espero.")
        assert events[-1][1]["reason"] == "completed"
        assert time.monotonic() - started < 2  # não esperou a atualização pendente
        assert order == ["inicio"] and board_store.load_board(journey.db, sid)["revision"] == 0  # nada gravado
        assert "postura: de pé" not in system_of(provider.stream_calls[-1])
        release.set()
        await settle(journey, sid)
        # A atualização seguinte lê as duas respostas (a cancelada e a nova) numa chamada só.
        last = provider.board_calls[-1][1]["content"]
        assert "Bruna se levanta." in last and "Ela pega a caneca." in last and "Olho para Bruna." in last
        board = board_store.load_board(journey.db, sid)
        assert board["message_id"] == store.last_message(journey.db, store.CHANNEL_SCENE, sid)["id"] != first["id"]
        assert by_name(board)["Bruna"]["posture"] == "de pé"


async def test_resposta_cancelada_depois_do_cancelamento_refaz_a_atualizacao(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    release = asyncio.Event()

    class Slow(FakeNarratorProvider):
        async def complete(self, messages, *, json_schema=None):
            if (json_schema or {}).get("title") == board_engine.SCHEMA_TITLE and not release.is_set():
                await release.wait()
            return await super().complete(messages, json_schema=json_schema)

    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        provider = Slow(delay=0, reply="Bruna se levanta.", board_completions=[
            update(present=[person("Bruna", posture="de pé")]),
        ])
        await reply(provider, journey, "Olho.")
        await asyncio.sleep(0.05)
        first = store.last_message(journey.db, store.CHANNEL_SCENE, sid)
        release.set()
        provider.reply, provider._delay = "palavra " * 40, 0.02
        cancel = asyncio.Event()
        plan = await asyncio.to_thread(narration.prepare_reply, journey, "De novo.", None)
        async for name, _ in narration.run_reply(provider, journey, plan, cancel):
            if name == "token":
                cancel.set()
        await asyncio.sleep(0.05)
        await settle(journey, sid)
        board = board_store.load_board(journey.db, sid)
        assert board["message_id"] == first["id"] and by_name(board)["Bruna"]["posture"] == "de pé"


async def test_continuidade_de_pe_por_15_turnos(env):  # noqa: F811
    """Cenário roteirizado (ADR-078, item 10): de pé no turno 0; nos 15 seguintes, a linha está no contexto."""
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        sid = open_scene(journey)["id"]
        provider = FakeNarratorProvider(delay=0, reply="Você se levanta do banco.", board_completions=[
            update(present=[person(PLAYER, posture="de pé")]),
        ])
        await reply(provider, journey, "Levanto.")
        await settle(journey, sid)
        line = f"- {PLAYER} (personagem do jogador): postura: de pé"
        for turn in range(1, 16):
            provider.reply = f"O tempo passa na estalagem (turno {turn})."
            await reply(provider, journey, f"Espero (turno {turn}).")
            assert line in system_of(provider.stream_calls[-1]), f"turno {turn}"
            await settle(journey, sid)
        assert len(provider.board_calls) == 16
        assert all("posture: de pé" in c[1]["content"] for c in provider.board_calls[1:])  # o extrator também a vê
        assert by_name(board_store.load_board(journey.db, sid))[PLAYER]["posture"] == "de pé"


# ------------------------------------------------------------------ abertura da Cena
FIGURE = "figura de teste"  # identificador do participante (sem nome) da proposta padrão do provedor falso


async def opening(provider, journey) -> list:
    plan = await asyncio.to_thread(narration.prepare_opening, journey)
    return [e async for e in narration.run_opening(provider, journey, plan, asyncio.Event())]


async def test_abertura_atualiza_o_quadro(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        provider = FakeNarratorProvider(delay=0, reply=f"Você está sentada perto da lareira. {FIGURE} espera de pé.",
                                        board_completions=[update(present=[person(PLAYER, posture="sentada"),
                                                                           person(FIGURE, posture="de pé")])])
        events = await opening(provider, journey)
        assert events[-1][1]["reason"] == "completed"
        sid, message = events[-1][1]["scene"]["id"], events[-1][1]["message"]
        await settle(journey, sid)
        [call_] = provider.board_calls
        assert "(nenhuma)" in call_[1]["content"] and "Você está sentada" in call_[1]["content"]
        board = board_store.load_board(journey.db, sid)
        assert board["message_id"] == message["id"]
        figure = npc_store.find_by_alias(journey.db, FIGURE)["name"]  # o extrator usou o identificador
        assert by_name(board)[PLAYER]["posture"] == "sentada" and by_name(board)[figure]["posture"] == "de pé"
        assert FIGURE not in by_name(board)  # sem pessoa repetida
        assert board_store.load_undo(journey.db, sid)["data"]["message_id"] is None  # o Quadro inicial
        await reply(provider, journey, "Levanto.")
        assert f"- {PLAYER} (personagem do jogador): postura: sentada" in system_of(provider.stream_calls[-1])


async def test_falha_do_extrator_na_abertura_nao_a_afeta(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        provider = FakeNarratorProvider(delay=0, reply="Você chega à estalagem.", board_completions=["lixo"] * 3)
        events = await opening(provider, journey)
        assert events[-1][1]["reason"] == "completed"
        sid = events[-1][1]["scene"]["id"]
        await settle(journey, sid)
        assert len(provider.board_calls) == 2  # 1 + 1 nova tentativa (ADR-080, item 4), ambas recusadas
        board = board_store.load_board(journey.db, sid)
        assert board["revision"] == 0 and board["message_id"] is None  # o Quadro inicial ficou
        assert [m["content"] for m in store.all_messages(journey.db)] == ["Você chega à estalagem."]


async def test_regenerar_e_continuar_a_abertura(env):  # noqa: F811
    _, _, journeys = env
    _, summary = create(journeys)
    with journeys.open_journey(summary.id) as journey:
        provider = FakeNarratorProvider(delay=0, reply="Você está deitada.", board_completions=[
            update(present=[person(PLAYER, posture="deitada")], new_threads=["Fio da primeira abertura"]),
            update(present=[person(PLAYER, holding="uma vela")]),
            update(present=[person(PLAYER, mood="atenta")]),
        ])
        events = await opening(provider, journey)
        sid = events[-1][1]["scene"]["id"]
        await settle(journey, sid)
        assert by_name(board_store.load_board(journey.db, sid))[PLAYER]["posture"] == "deitada"
        # Regenerar a abertura: o Quadro volta ao inicial e o extrator roda sobre a abertura nova.
        provider.reply = "Você está de pé, com uma vela."
        plan = narration.prepare_redo(journey, store.CHANNEL_SCENE, continuing=False)
        assert plan.opening
        events = [e async for e in narration.run_regenerate(provider, journey, plan, asyncio.Event())]
        assert events[-1][1]["replaced"] is True
        assert ctx.BOARD_HEADING not in system_of(provider.stream_calls[-1])  # o contexto de abertura não o recebe
        await settle(journey, sid)
        board = board_store.load_board(journey.db, sid)
        me = by_name(board)[PLAYER]
        assert me["posture"] == "" and me["holding"] == "uma vela" and board["threads"] == []
        assert "deitada" not in provider.board_calls[1][1]["content"]
        # Continuar a abertura: atualiza como resposta nova, lendo a abertura inteira.
        provider.reply = "Lá fora, chove."
        plan = narration.prepare_redo(journey, store.CHANNEL_SCENE, continuing=True)
        [e async for e in narration.run_continue(provider, journey, plan, asyncio.Event())]
        await settle(journey, sid)
        assert "uma vela. Lá fora, chove." in provider.board_calls[2][1]["content"]
        me = by_name(board_store.load_board(journey.db, sid))[PLAYER]
        assert me["holding"] == "uma vela" and me["mood"] == "atenta"
        # Regenerar a abertura e cancelar com texto: a cancelada não atualiza; o Quadro volta ao inicial.
        provider.reply, provider._delay = "palavra " * 50, 0.02
        cancel = asyncio.Event()
        plan = narration.prepare_redo(journey, store.CHANNEL_SCENE, continuing=False)
        async for name, _ in narration.run_regenerate(provider, journey, plan, cancel):
            if name == "token":
                cancel.set()
        await settle(journey, sid)
        assert len(provider.board_calls) == 3
        me = by_name(board_store.load_board(journey.db, sid))[PLAYER]
        assert me["holding"] == "" and me["mood"] == ""


# ------------------------------------------------------------------ API (só leitura)
def test_api_quadro_da_cena_aberta(make):  # noqa: F811
    provider = FakeNarratorProvider(delay=0, board_completions=[
        update(present=[person(FIGURE, posture="encostada na parede")]),
    ])
    srv = make(provider)
    open_new_journey(srv)
    r = call(srv, "GET", "/journeys/current/scene/board")
    assert r.status_code == 200 and r.json() == {"scene_id": None, "board": None}
    provider.reply = "A figura de teste observa você."
    stream(srv, "/journeys/current/opening")
    scene = history(srv)["scene"]
    body = call(srv, "GET", "/journeys/current/scene/board").json()
    assert body["scene_id"] == scene["id"] and body["board"]["provenance"] == "narrada"
    present = [p["name"] for p in body["board"]["present"]]
    assert present[:2] == [PLAYER, FIGURE] and len(present) == 3  # + um NPC sorteado (elenco)
    # Nome não descoberto: o Quadro da API mostra o identificador, nunca o nome sorteado.
    # A abertura atualiza o Quadro em segundo plano (a figura aparece no texto dela).
    opening_id = history(srv)["messages"][0]["id"]
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        board = call(srv, "GET", "/journeys/current/scene/board").json()["board"]
        if board["message_id"] == opening_id:
            break
        time.sleep(0.02)
    assert board["message_id"] == opening_id and board["present"][1]["posture"] == "encostada na parede"
    stream(srv, "/journeys/current/messages", json={"content": "Olho para a figura."})
    assert call(srv, "POST", "/journeys/current/scene/board").status_code == 405  # sem escrita nesta fatia
    assert call(srv, "POST", "/journeys/current/scene/close").status_code == 200
    assert call(srv, "GET", "/journeys/current/scene/board").json() == {"scene_id": None, "board": None}
