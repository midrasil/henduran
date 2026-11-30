"""Melhorar texto do campo de escrita (``POST /narrator/improve``; ``09-tela-da-jornada.md``, item 2.10)."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Iterator

import httpx
import pytest

from henduran.narrative import context as ctx
from henduran.narrative import improve as engine
from henduran.narrative.scene import RETRIES
from henduran.providers.base import ProviderUnavailable
from henduran.providers.fake import FakeNarratorProvider
from henduran.services.narration import PLAYER_MESSAGE_MAX
from henduran.storage import journeys as journeys_mod
from henduran.worldgen import generate_world

from .conftest import TOKEN, parse_sse, run_server
from .test_api_narration import call, history, open_new_journey, serve, stream

AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture(autouse=True)
def _no_journey_left_open() -> Iterator[None]:
    yield
    journeys_mod._process_open["id"] = None


@pytest.fixture
def server():
    with run_server(FakeNarratorProvider(delay=0), fill_timeout=5) as srv:
        yield srv


def improve(srv, body) -> tuple[int, object]:
    r = httpx.post(f"{srv.base_url}/narrator/improve", headers=AUTH, json=body, timeout=30)
    return r.status_code, (parse_sse(r.text) if r.status_code == 200 else r.json())


def result(events) -> dict:
    assert [n for n, _ in events][0] == "start"
    name, data = events[-1]
    assert name == "done", events
    assert data["reason"] == "completed" and data["kind"] == "improve"
    return data["result"]


def test_exige_token(server):
    assert httpx.post(f"{server.base_url}/narrator/improve", json={"text": "oi"}).status_code == 401


def test_devolve_o_texto_melhorado_e_manda_o_prompt_com_as_regras(server):
    server.provider.completions.append(json.dumps({"text": 'Pego a maçã e digo: "Tu é feio, macho."'}))
    status, events = improve(server, {"text": '  pego a maca e digo "Tu é feio macho"  '})
    assert status == 200
    assert result(events) == {"text": 'Pego a maçã e digo: "Tu é feio, macho."'}
    messages, schema = server.provider.complete_calls[-1]
    assert messages[0]["role"] == "system" and messages[0]["content"] == engine.SYSTEM
    system = messages[0]["content"]
    for piece in ("Não mude o que o personagem faz nem o que ele diz", "Não acrescente", '"assim"', "*assim*",
                  "português do Brasil"):
        assert piece in system
    # O texto do jogador vai inteiro (sem os espaços das pontas), entre os delimitadores.
    assert '<<<\npego a maca e digo "Tu é feio macho"\n>>>' in messages[1]["content"]
    assert "1 fala marcada" in messages[1]["content"]
    assert schema["title"] == "melhorar_texto" and schema["properties"]["text"]["maxLength"] == PLAYER_MESSAGE_MAX


def test_provedor_falso_devolve_o_texto_com_as_marcas(server):
    _, events = improve(server, {"text": 'olho a porta *e bato* "tem alguém"'})
    assert result(events) == {"text": 'Olho a porta *e bato* "tem alguém"'}


def test_pedido_invalido(server):
    for body, code in (
        ({}, "texto_invalido"),
        ({"text": "   "}, "texto_invalido"),
        ({"text": 3}, "texto_invalido"),
        ({"text": "x" * (PLAYER_MESSAGE_MAX + 1)}, "texto_invalido"),
        ({"text": "a\x00b"}, "texto_invalido"),
        ({"text": "oi", "channel": "cena"}, "corpo_invalido"),
    ):
        status, response = improve(server, body)
        assert status == 422 and response["detail"]["code"] == code, body
    assert server.provider.complete_calls == []


def test_falas_criadas_ou_apagadas_e_acoes_perdidas_voltam_ao_modelo(server):
    server.provider.completions.extend([
        "não é json",
        json.dumps({"text": 'Bato na porta. "Abram!" "Agora!"'}),  # uma fala a mais
        json.dumps({"text": "Bato na porta e peço que abram."}),  # perdeu a fala e a ação
        json.dumps({"text": '*Bato na porta.* "Abram!"'}),
    ])
    _, events = improve(server, {"text": '*bato na porta* "abram!"'})
    assert [n for n, _ in events] == ["start", "error"]
    assert events[-1][1]["code"] == "proposta_invalida"
    assert "não mudou" in events[-1][1]["message"]
    retries = [c[0][-1]["content"] for c in server.provider.complete_calls[1:]]
    assert len(retries) == RETRIES and "recusada" in retries[0] and "o melhorado tem 2" in retries[1]
    # A próxima tentativa válida passa.
    _, events = improve(server, {"text": '*bato na porta* "abram!"'})
    assert result(events) == {"text": '*Bato na porta.* "Abram!"'}
    server.provider.completions.extend([json.dumps({"text": "Bato na porta e espero."})])
    _, events = improve(server, {"text": "*bato na porta* e espero"})
    assert "asteriscos" in server.provider.complete_calls[-1][0][-1]["content"]


def test_contagem_de_marcas():
    assert engine.speech_count('Digo "oi" e “tchau”.\n\nE "mais uma"') == 3
    assert engine.speech_count('aspas abertas "sem fechar') == 0
    assert engine.speech_count('vazia "" e só espaços "  " não contam') == 0
    assert engine.speech_count('"" depois "uma"') == 1  # pares da esquerda para a direita
    assert engine.speech_count('"Abram!" "Agora!"') == 2
    assert engine.action_count('*pulo* e **corro** "fala com *asterisco*"') == 2


class NoModel(FakeNarratorProvider):
    async def complete(self, messages, *, json_schema=None):
        raise ProviderUnavailable("Nenhum modelo de IA escolhido. Abra a aba Modelos e escolha um.", "no_model")


class Slow(FakeNarratorProvider):
    def __init__(self) -> None:
        super().__init__(delay=0)
        self.cancelled = False

    async def complete(self, messages, *, json_schema=None):
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        return "{}"


def test_sem_modelo_e_tempo_limite():
    with run_server(NoModel(delay=0)) as srv:
        _, events = improve(srv, {"text": "oi"})
    assert events[-1] == ("error", {"message": "Nenhum modelo de IA escolhido. Abra a aba Modelos e escolha um.", "code": "no_model"})
    with run_server(Slow(), fill_timeout=0.2) as srv:
        _, events = improve(srv, {"text": "oi"})
    assert events[-1][0] == "error" and events[-1][1]["code"] == "tempo_esgotado"


def test_cancelar_interrompe_e_nao_devolve_nada():
    provider = Slow()
    with run_server(provider) as srv:
        raw: list[str] = []
        with httpx.Client(timeout=30) as client:
            with client.stream("POST", f"{srv.base_url}/narrator/improve", headers=AUTH, json={"text": "oi"}) as r:
                sent = False
                for line in r.iter_lines():
                    raw.append(line)
                    if not sent and line.startswith("data:"):
                        gid = json.loads(line[5:])["id"]
                        assert client.post(f"{srv.base_url}/chat/{gid}/cancel", headers=AUTH).status_code == 200
                        sent = True
        assert parse_sse("\n".join(raw) + "\n")[-1] == ("done", {"reason": "cancelled"})
        assert provider.cancelled and srv.app.state.generations == {}


def _db_digest(root) -> dict[str, str]:
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("journey.db*"))
        if p.is_file()
    }


def test_nao_grava_nada_na_jornada_aberta(tmp_path):
    provider = FakeNarratorProvider(delay=0)
    with serve(tmp_path, provider) as srv:
        open_new_journey(srv)
        stream(srv, "/journeys/current/opening")
        before = history(srv)
        events_before = call(srv, "GET", "/journeys/current/events").json()
        digest = _db_digest(srv.paths.journeys_dir)
        assert digest, "o banco da Jornada deveria existir"
        streamed = len(provider.stream_calls)
        _, events = improve(srv, {"text": 'abro a porta e digo "boa noite"'})
        assert result(events) == {"text": 'Abro a porta e digo "boa noite"'}
        assert history(srv) == before
        assert call(srv, "GET", "/journeys/current/events").json() == events_before
        assert _db_digest(srv.paths.journeys_dir) == digest
        assert len(provider.stream_calls) == streamed
        # O texto melhorado não entra no contexto da próxima resposta do Narrador.
        stream(srv, "/journeys/current/messages", json={"content": "Espero."})
        context = "\n".join(m["content"] for m in provider.stream_calls[-1])
        assert "boa noite" not in context and "<<<" not in context


def test_so_os_prompts_da_cena_trazem_a_convencao_de_marcas():
    world = generate_world(476)["content"]
    convention = ctx.FORMAT_CONVENTION
    assert '"assim"' in convention and "*assim*" in convention and "narração" in convention
    assert "Pensamentos de personagens não são expressos no chat" in convention
    scene = {"place_id": world["places"][1]["id"], "day_period": "noite", "motive": "Fuga", "participants": []}
    aduran = ctx.chat_context(world=world, character=None, day_period="noite", scene=None, history=[])
    during = ctx.chat_context(world=world, character=None, day_period="noite", scene=None, history=[],
                              scene_reference=scene)
    in_scene = ctx.chat_context(world=world, character=None, day_period="noite", scene=scene, history=[])
    opening = ctx.opening_narration_context(world=world, character=None, scene=scene, tone=None)
    for messages in (in_scene, opening):
        assert convention in messages[0]["content"]
    # O chat do Aduran mantém texto normal (decisão do responsável em 2026-11-30).
    for messages in (aduran, during):
        assert convention not in messages[0]["content"]
        assert "Formatação do texto do chat" not in messages[0]["content"] and "*assim*" not in messages[0]["content"]
