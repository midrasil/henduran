-- 0009: NPCs, memórias dos NPCs e Diário do jogador (ADR-078, item 6; ADR-080; elenco-da-cena.md).
-- Só a parte NARRATIVA da ficha: nenhum campo de regra (atributos, perícias, Vida, Vontade, patamar);
-- os Stats aguardam a fatia 3 do Astra. Quem grava é o motor: o elenco da Cena e o sorteio por código,
-- o agente Criador de NPCs e o extrator do Quadro da Cena, sempre depois de validar a proposta. O
-- jogador pode corrigir a ficha; um campo corrigido (listado em "corrected") nunca é sobrescrito.

-- NPCs registrados na Jornada. name_key: o nome normalizado (espaços e maiúsculas), único na
-- Jornada; o motor o calcula. gender, age, traits e attitude vêm do sorteio (elenco-da-cena.md,
-- seções 3 a 5); traits: array JSON com os dois polos sorteados. home_place_id: onde costuma estar
-- (lugar do Mundo ou da Jornada; nulo = não ligado a um lugar). Campos da ficha narrativa: texto
-- vazio = ainda não escrito. sheet_source: 'tabela' (só o sorteio e a reserva) ou 'agente' (escrita
-- pelo Criador de NPCs); sheet_pending = 1 enquanto o Criador ainda deve escrever a ficha.
-- corrected: array JSON com os nomes dos campos editados pelo jogador. secret_revealed: o jogador
-- pediu para ver o segredo no Diário (a interface o esconde até lá). origin: 'elenco' (montado pelo
-- motor ao preparar a Cena) ou 'improviso' (registrado pelo extrator a partir do texto do Narrador);
-- origin_message_id: a resposta que o registrou (só nos improvisados; regenerá-la o desfaz).
CREATE TABLE npcs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
    name_key TEXT NOT NULL UNIQUE CHECK (length(name_key) BETWEEN 1 AND 80),
    role TEXT NOT NULL CHECK (length(role) BETWEEN 1 AND 60),
    gender TEXT NOT NULL CHECK (gender IN ('mulher', 'homem')),
    age TEXT NOT NULL CHECK (age IN ('criança', 'jovem', 'adulto', 'maduro', 'idoso')),
    traits TEXT NOT NULL DEFAULT '[]'
        CHECK (json_valid(traits) AND json_type(traits) = 'array' AND length(traits) <= 400),
    attitude TEXT NOT NULL DEFAULT 'neutra' CHECK (attitude IN ('cordial', 'neutra', 'desconfiada')),
    home_place_id TEXT CHECK (home_place_id IS NULL OR length(home_place_id) BETWEEN 1 AND 40),
    appearance TEXT NOT NULL DEFAULT '' CHECK (length(appearance) <= 500),
    voice TEXT NOT NULL DEFAULT '' CHECK (length(voice) <= 300),
    sample_line TEXT NOT NULL DEFAULT '' CHECK (length(sample_line) <= 300),
    mannerisms TEXT NOT NULL DEFAULT '' CHECK (length(mannerisms) <= 300),
    never_would TEXT NOT NULL DEFAULT '' CHECK (length(never_would) <= 300),
    wants TEXT NOT NULL DEFAULT '' CHECK (length(wants) <= 300),
    fears TEXT NOT NULL DEFAULT '' CHECK (length(fears) <= 300),
    secret TEXT NOT NULL DEFAULT '' CHECK (length(secret) <= 500),
    state TEXT NOT NULL DEFAULT '' CHECK (length(state) <= 300),
    sheet_source TEXT NOT NULL DEFAULT 'tabela' CHECK (sheet_source IN ('tabela', 'agente')),
    sheet_pending INTEGER NOT NULL DEFAULT 0 CHECK (sheet_pending IN (0, 1)),
    corrected TEXT NOT NULL DEFAULT '[]'
        CHECK (json_valid(corrected) AND json_type(corrected) = 'array' AND length(corrected) <= 400),
    secret_revealed INTEGER NOT NULL DEFAULT 0 CHECK (secret_revealed IN (0, 1)),
    origin TEXT NOT NULL CHECK (origin IN ('elenco', 'improviso')),
    origin_scene_id INTEGER REFERENCES scenes (id),
    origin_message_id INTEGER REFERENCES messages (id),
    last_seen_scene_id INTEGER REFERENCES scenes (id),
    last_seen_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX npcs_by_place ON npcs (home_place_id, last_seen_at);

-- O que cada NPC sabe e lembra, acrescentado pelo extrator do Quadro (ou pelo jogador).
-- confidence: como o NPC sabe ('viu', 'ouviu dizer' ou 'suspeita'). source: quem registrou
-- ('extrator' ou 'jogador'). scene_id e message_id: a Cena e a resposta de origem (regenerar a
-- resposta apaga as memórias que ela criou). corrected: editada pelo jogador (o extrator nunca a muda).
CREATE TABLE npc_memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    npc_id INTEGER NOT NULL REFERENCES npcs (id) ON DELETE CASCADE,
    text TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 200),
    confidence TEXT NOT NULL CHECK (confidence IN ('viu', 'ouviu dizer', 'suspeita')),
    source TEXT NOT NULL DEFAULT 'extrator' CHECK (source IN ('extrator', 'jogador')),
    scene_id INTEGER REFERENCES scenes (id),
    message_id INTEGER REFERENCES messages (id),
    corrected INTEGER NOT NULL DEFAULT 0 CHECK (corrected IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE INDEX npc_memories_by_npc ON npc_memories (npc_id, id);

-- "O que sei" do Diário: o que a PERSONAGEM do jogador descobriu, por assunto, com a origem
-- ('viu', 'ouviu dizer' ou 'suspeita') e a Cena. O Narrador pode saber mais.
CREATE TABLE player_knowledge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject TEXT NOT NULL CHECK (length(subject) BETWEEN 1 AND 80),
    text TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 200),
    origin TEXT NOT NULL CHECK (origin IN ('viu', 'ouviu dizer', 'suspeita')),
    scene_id INTEGER REFERENCES scenes (id),
    message_id INTEGER REFERENCES messages (id),
    corrected INTEGER NOT NULL DEFAULT 0 CHECK (corrected IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE INDEX player_knowledge_by_subject ON player_knowledge (subject, id);

-- Anotações do jogador no Diário (o Narrador não as lê). npc_id: a anotação é sobre um NPC (opcional).
CREATE TABLE player_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 2000),
    npc_id INTEGER REFERENCES npcs (id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX player_notes_by_npc ON player_notes (npc_id, id);
