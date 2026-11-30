-- 0008: Quadro da Cena (ADR-078, itens 2 e 3; fatia 1). Ficha curta do estado NARRATIVO da Cena
-- aberta: lugar, momento e clima narrados, quem está presente (postura, posição, o que segura e
-- humor) e os fios em aberto. A procedência é sempre "narrada", nunca oficial, e não há números
-- de regra (nada de Vida, Vontade ou dano). Quem grava é o motor, depois de validar a proposta
-- do extrator; uma linha corrigida pelo jogador (corrected = 1) nunca é alterada pelo extrator.

-- Uma linha por Cena. place, moment e weather: texto curto narrado (vazio = não informado);
-- o lugar e o período oficiais continuam em scenes e journey_meta. message_id: a resposta do
-- Narrador que fez a última atualização (nulo = Quadro inicial). revision: sobe a cada escrita,
-- para o motor descartar uma atualização calculada sobre um Quadro que já mudou.
CREATE TABLE scene_board (
    scene_id INTEGER PRIMARY KEY REFERENCES scenes (id),
    place TEXT NOT NULL DEFAULT '' CHECK (length(place) <= 200),
    moment TEXT NOT NULL DEFAULT '' CHECK (length(moment) <= 120),
    weather TEXT NOT NULL DEFAULT '' CHECK (length(weather) <= 120),
    message_id INTEGER REFERENCES messages (id),
    revision INTEGER NOT NULL DEFAULT 0 CHECK (revision >= 0),
    updated_at TEXT NOT NULL
);

-- Quem está presente na Cena. is_player: o personagem do jogador (no máximo um por Cena).
-- Campos vazios = não informado.
CREATE TABLE scene_presence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scene_id INTEGER NOT NULL REFERENCES scene_board (scene_id),
    name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
    is_player INTEGER NOT NULL DEFAULT 0 CHECK (is_player IN (0, 1)),
    posture TEXT NOT NULL DEFAULT '' CHECK (length(posture) <= 80),
    position TEXT NOT NULL DEFAULT '' CHECK (length(position) <= 120),
    holding TEXT NOT NULL DEFAULT '' CHECK (length(holding) <= 120),
    mood TEXT NOT NULL DEFAULT '' CHECK (length(mood) <= 80),
    corrected INTEGER NOT NULL DEFAULT 0 CHECK (corrected IN (0, 1)),
    UNIQUE (scene_id, name)
);

CREATE UNIQUE INDEX scene_presence_one_player ON scene_presence (scene_id) WHERE is_player = 1;

-- Fios em aberto (perguntas e pendências da Cena). Resolvidos continuam gravados.
CREATE TABLE scene_threads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scene_id INTEGER NOT NULL REFERENCES scene_board (scene_id),
    text TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 200),
    status TEXT NOT NULL DEFAULT 'aberto' CHECK (status IN ('aberto', 'resolvido')),
    corrected INTEGER NOT NULL DEFAULT 0 CHECK (corrected IN (0, 1))
);

CREATE INDEX scene_threads_by_scene ON scene_threads (scene_id, id);

-- Estado anterior à última atualização do Quadro por Cena (objeto JSON), para regenerar a
-- resposta message_id: o motor restaura este estado e roda o extrator de novo.
CREATE TABLE scene_board_undo (
    scene_id INTEGER PRIMARY KEY REFERENCES scene_board (scene_id),
    message_id INTEGER NOT NULL REFERENCES messages (id),
    data TEXT NOT NULL CHECK (json_valid(data) AND json_type(data) = 'object' AND length(data) <= 20000),
    created_at TEXT NOT NULL
);
