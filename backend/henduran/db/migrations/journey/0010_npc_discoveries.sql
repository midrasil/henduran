-- 0010: descoberta da ficha do NPC por blocos (ADR-078, item 6; decisão do responsável em 2026-11-30,
-- no estilo do Hidden Door). A ficha se abre conforme a personagem descobre na Cena: identidade,
-- memórias e estado atual são sempre visíveis; os blocos 'personalidade' (traços, trejeitos, fala de
-- exemplo, o que nunca faria), 'motivacoes' (quer, teme) e 'segredo' ficam escondidos até descobertos.
--
-- Descobrir é ESTADO NARRATIVO: o motor grava quando o extrator do Quadro aponta que a resposta do
-- Narrador mostrou aquele aspecto à personagem (scene_id e message_id: a origem, para desfazer ao
-- regenerar). Espiar é só da INTERFACE: o jogador pede para ver um bloco ainda não descoberto (spoiler);
-- não muda o que a personagem sabe nem o que o Narrador recebe.

-- Um bloco descoberto por NPC (descobrir de novo não muda nada).
CREATE TABLE npc_discoveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    npc_id INTEGER NOT NULL REFERENCES npcs (id) ON DELETE CASCADE,
    block TEXT NOT NULL CHECK (block IN ('personalidade', 'motivacoes', 'segredo')),
    scene_id INTEGER REFERENCES scenes (id),
    message_id INTEGER REFERENCES messages (id),
    created_at TEXT NOT NULL,
    UNIQUE (npc_id, block)
);

-- Blocos espiados pelo jogador no Diário (substitui npcs.secret_revealed, que fica sem uso).
CREATE TABLE npc_peeks (
    npc_id INTEGER NOT NULL REFERENCES npcs (id) ON DELETE CASCADE,
    block TEXT NOT NULL CHECK (block IN ('personalidade', 'motivacoes', 'segredo')),
    created_at TEXT NOT NULL,
    PRIMARY KEY (npc_id, block)
);

-- O segredo já revelado no Diário (0009) vira o bloco 'segredo' espiado.
INSERT INTO npc_peeks (npc_id, block, created_at)
    SELECT id, 'segredo', updated_at FROM npcs WHERE secret_revealed = 1;
