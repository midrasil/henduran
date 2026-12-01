-- 0011: nome, identificador e descrição do NPC separados; descoberta do nome; vínculo registro–NPC no
-- "O que sei"; marca "novo" do Diário (09-tela-da-jornada.md, item 2.9, aprovado em 2026-11-30; decisões
-- do planejador na rodada 3 dos NPCs).
--
-- alias: o identificador curto, em minúscula, até 24 caracteres e único na Jornada (o motor garante;
-- "jovem pastora"), mostrado enquanto a personagem não sabe o nome. descriptor: a frase da Cena em que o
-- NPC apareceu ("primeira impressão"). unnamed = 1: NPC antigo cujo campo name guardava uma descrição (não
-- tem nome real; o motor nunca inventa um): name continua sendo a chave interna dele no Quadro.
ALTER TABLE npcs ADD COLUMN alias TEXT NOT NULL DEFAULT '' CHECK (length(alias) <= 24);
ALTER TABLE npcs ADD COLUMN descriptor TEXT NOT NULL DEFAULT '' CHECK (length(descriptor) <= 200);
ALTER TABLE npcs ADD COLUMN unnamed INTEGER NOT NULL DEFAULT 0 CHECK (unnamed IN (0, 1));

-- NPCs já salvos: um name "claramente descritivo" vira descriptor (unnamed = 1). Regra (a mesma de
-- henduran.narrative.cast.looks_descriptive): começa por letra minúscula, ou por artigo (o, a, os, as,
-- um, uma, uns, umas), ou tem 5 palavras ou mais, ou tem alguma palavra em minúscula além de de, da, do,
-- das, dos, e. Nomes como "Osvaldo" ou "Mestre Aldo da Ponte" ficam como nome.
UPDATE npcs SET descriptor = substr(name, 1, 200), unnamed = 1
WHERE name GLOB '[a-zà-ÿ]*'
   OR lower(name) LIKE 'o %' OR lower(name) LIKE 'a %' OR lower(name) LIKE 'os %' OR lower(name) LIKE 'as %'
   OR lower(name) LIKE 'um %' OR lower(name) LIKE 'uma %' OR lower(name) LIKE 'uns %' OR lower(name) LIKE 'umas %'
   OR length(name) - length(replace(name, ' ', '')) >= 4
   OR replace(replace(replace(replace(replace(replace(' ' || name || ' ', ' de ', ' '), ' da ', ' '), ' do ', ' '),
          ' das ', ' '), ' dos ', ' '), ' e ', ' ') GLOB '* [a-zà-ÿ]*';

-- Identificador dos NPCs já salvos: o papel em minúscula (até 24 caracteres); repetido, ganha " 2", " 3"...
-- na ordem de criação (a mesma regra do motor, henduran.narrative.cast.unique_alias).
UPDATE npcs SET alias = (
    SELECT CASE WHEN r.n = 1 THEN r.base
                ELSE rtrim(substr(r.base, 1, 24 - length(' ' || r.n))) || ' ' || r.n END
    FROM (SELECT id, base, ROW_NUMBER() OVER (PARTITION BY base ORDER BY id) AS n
          FROM (SELECT id, rtrim(substr(lower(trim(role)), 1, 24)) AS base FROM npcs)) AS r
    WHERE r.id = npcs.id
);

CREATE UNIQUE INDEX npcs_by_alias ON npcs (alias);

-- Descoberta do nome: mais um bloco ('nome') no mecanismo da 0010, que não pode ser espiado (npc_peeks
-- continua só com os três blocos da ficha). source: quem a registrou ('extrator', ao ler a resposta do
-- Narrador; 'elenco', participante da proposta que já trazia o nome; 'improviso', NPC que o Narrador
-- apresentou pelo nome; 'migracao', NPC salvo antes desta migração com um nome). how: como a personagem
-- descobriu o nome ('se apresentou', 'alguém disse' ou 'leu'; vazio fora do extrator). message_id: a
-- resposta de origem (regenerá-la desfaz a descoberta).
CREATE TABLE npc_discoveries_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    npc_id INTEGER NOT NULL REFERENCES npcs (id) ON DELETE CASCADE,
    block TEXT NOT NULL CHECK (block IN ('nome', 'personalidade', 'motivacoes', 'segredo')),
    scene_id INTEGER REFERENCES scenes (id),
    message_id INTEGER REFERENCES messages (id),
    source TEXT NOT NULL DEFAULT 'extrator' CHECK (source IN ('extrator', 'elenco', 'improviso', 'migracao')),
    how TEXT NOT NULL DEFAULT '' CHECK (how IN ('', 'se apresentou', 'alguém disse', 'leu')),
    created_at TEXT NOT NULL,
    UNIQUE (npc_id, block)
);

INSERT INTO npc_discoveries_new (id, npc_id, block, scene_id, message_id, created_at)
    SELECT id, npc_id, block, scene_id, message_id, created_at FROM npc_discoveries;

DROP TABLE npc_discoveries;

ALTER TABLE npc_discoveries_new RENAME TO npc_discoveries;

-- NPCs salvos com um nome: o Diário já o mostrava; o nome continua conhecido.
INSERT INTO npc_discoveries (npc_id, block, scene_id, message_id, source, created_at)
    SELECT id, 'nome', origin_scene_id, NULL, 'migracao', created_at FROM npcs WHERE unnamed = 0;

-- Vínculo registro–NPC do "O que sei": as pessoas a que cada registro se refere (o extrator as aponta; o
-- motor só grava NPCs registrados e descarta o resto). Registros antigos cujo assunto é o nome de um NPC
-- ficam ligados a ele.
CREATE TABLE player_knowledge_npcs (
    knowledge_id INTEGER NOT NULL REFERENCES player_knowledge (id) ON DELETE CASCADE,
    npc_id INTEGER NOT NULL REFERENCES npcs (id) ON DELETE CASCADE,
    PRIMARY KEY (knowledge_id, npc_id)
);

CREATE INDEX player_knowledge_npcs_by_npc ON player_knowledge_npcs (npc_id, knowledge_id);

INSERT OR IGNORE INTO player_knowledge_npcs (knowledge_id, npc_id)
    SELECT k.id, n.id FROM player_knowledge k JOIN npcs n ON n.name_key = lower(trim(k.subject));

-- Log: a entrada "Nome" (a descoberta de um nome; data: npc_id, name, alias, article, how, message_id).
CREATE TABLE events_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK (kind IN ('cena_aberta', 'cena_encerrada', 'lugar', 'cena_renomeada', 'nome')),
    scene_id INTEGER REFERENCES scenes (id),
    data TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(data) AND json_type(data) = 'object'),
    day_period TEXT CHECK (day_period IS NULL OR length(day_period) BETWEEN 1 AND 40),
    calendar_year INTEGER CHECK (calendar_year IS NULL OR calendar_year >= 1),
    calendar_month INTEGER CHECK (calendar_month IS NULL OR calendar_month BETWEEN 1 AND 14),
    calendar_day INTEGER CHECK (calendar_day IS NULL OR calendar_day BETWEEN 1 AND 40),
    created_at TEXT NOT NULL
);

INSERT INTO events_new (id, kind, scene_id, data, day_period, calendar_year, calendar_month, calendar_day, created_at)
    SELECT id, kind, scene_id, data, day_period, calendar_year, calendar_month, calendar_day, created_at FROM events;

DROP TABLE events;

ALTER TABLE events_new RENAME TO events;

CREATE INDEX events_by_scene ON events (scene_id, id);

-- Marca "novo" do Diário: diary_opened_at é a última abertura; diary_since, a abertura anterior a ela (o
-- que entrou depois de diary_since é "novo"). Nulo = o Diário nunca foi aberto (tudo é novo).
ALTER TABLE journey_meta ADD COLUMN diary_opened_at TEXT;
ALTER TABLE journey_meta ADD COLUMN diary_since TEXT;
