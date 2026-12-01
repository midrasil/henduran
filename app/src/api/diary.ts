/**
 * Cliente das rotas do Diário (backend/README.md, "API"; ADR-078, item 6; 09-tela-da-jornada.md, item 2.9):
 * Conhecidos (lista e ficha), "O que sei", espiar blocos da ficha, anotações e a marca "novo".
 *
 * A ficha vem inteira do serviço, com `discovered` (blocos que a personagem já descobriu na história)
 * e `peeked` (blocos que o jogador espiou no Diário). Quem esconde o que não foi descoberto é a
 * interface; espiar não muda o que a personagem sabe.
 *
 * O **nome** é diferente: enquanto a personagem não o descobre, o serviço devolve `name: null` e só o
 * identificador curto (`alias`). Nenhum campo traz o nome não descoberto, e ele não pode ser espiado;
 * por isso `name` nunca é tratado como texto garantido.
 */
import type { BackendInfo } from "./backend";
import { request } from "./engine";

const CURRENT = "/journeys/current";

export type NpcBlock = "personalidade" | "motivacoes" | "segredo";
export const NPC_BLOCKS: NpcBlock[] = ["personalidade", "motivacoes", "segredo"];
export type KnowledgeOrigin = "viu" | "ouviu dizer" | "suspeita";
export type NpcFilter = "todos" | "nesta_cena" | "fora_da_cena";
/** Artigo do NPC, derivado do gênero que o elenco sorteia ("a jovem pastora", "o homem de capa"). */
export type NpcArticle = "a" | "o";

export interface NpcDiscovery {
  block: NpcBlock;
  scene_id: number | null;
  scene_number: number | null;
  created_at: string;
}

/** Registro da descoberta do nome: sem ele, o nome não existe para a interface. */
export interface NpcNameFound {
  scene_id: number | null;
  scene_number: number | null;
  message_id: number | null;
  /** `extrator`, `elenco`, `improviso` ou `migracao`. */
  source: string;
  /** `se apresentou`, `alguém disse`, `leu`; vazio fora do extrator. */
  how: string;
  created_at: string;
}

/** Uma pessoa ligada a um registro do "O que sei" (o chip). */
export interface NpcPerson {
  id: number;
  /** Nulo enquanto o nome não foi descoberto. */
  name: string | null;
  alias: string | null;
  article: NpcArticle;
}

export interface NpcCard {
  id: number;
  /** Nulo enquanto a personagem não descobriu o nome. */
  name: string | null;
  /** Identificador curto, em minúscula ("jovem pastora"); "desconhecido" quando falta. */
  alias: string | null;
  article: NpcArticle;
  /** A frase da Cena em que apareceu (primeira impressão). */
  descriptor: string | null;
  name_found: NpcNameFound | null;
  /** O nome foi descoberto (pelo extrator) depois da abertura anterior do Diário. */
  name_new: boolean;
  role: string;
  gender: string;
  age: string;
  attitude: string;
  home_place_id: string | null;
  home_place_name: string | null;
  in_scene: boolean;
  last_seen_scene_id: number | null;
  last_seen_scene_number: number | null;
  last_seen_at: string | null;
  origin_scene_id: number | null;
  origin_scene_number: number | null;
  /** Registros do "O que sei" ligados a ele. */
  knowledge_count: number;
  /** O NPC entrou depois da abertura anterior do Diário. */
  new: boolean;
  discovered: NpcDiscovery[];
  peeked: NpcBlock[];
  little_known: boolean;
}

export interface NpcMemory {
  id: number;
  text: string;
  confidence: KnowledgeOrigin;
  source: string;
  scene_id: number | null;
  scene_number: number | null;
  message_id: number | null;
  corrected: boolean;
  created_at: string;
}

export interface NpcPresence {
  name: string;
  is_player: boolean;
  posture: string;
  position: string;
  holding: string;
  mood: string;
  corrected: boolean;
}

export interface DiaryNote {
  id: number;
  text: string;
  npc_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeItem {
  id: number;
  text: string;
  origin: KnowledgeOrigin;
  scene_id: number | null;
  scene_number: number | null;
  corrected: boolean;
  created_at: string;
  /** NPCs ligados ao registro (os chips). */
  people: NpcPerson[];
  /** Entrou depois da abertura anterior do Diário. */
  new: boolean;
}

export interface KnowledgeGroup {
  subject: string;
  items: KnowledgeItem[];
}

export interface NpcSheet extends NpcCard {
  traits: string[];
  appearance: string;
  voice: string;
  sample_line: string;
  mannerisms: string;
  never_would: string;
  wants: string;
  fears: string;
  secret: string;
  state: string;
  presence: NpcPresence | null;
  memories: NpcMemory[];
  /** Registros do "O que sei" ligados a ele. */
  knowledge: KnowledgeItem[];
  notes: DiaryNote[];
}

/** Resposta de `POST /diary/open`: `since` é a abertura anterior (nula na primeira, quando tudo é novo). */
export interface DiaryOpened {
  opened_at: string;
  since: string | null;
}

export const fetchNpcs = (info: BackendInfo, filter: NpcFilter = "todos") =>
  request<{ filter: NpcFilter; npcs: NpcCard[] }>(info, `${CURRENT}/npcs?filter=${encodeURIComponent(filter)}`);

export const fetchNpc = (info: BackendInfo, id: number) => request<{ npc: NpcSheet }>(info, `${CURRENT}/npcs/${id}`);

/** Espia (`peeked` verdadeiro) ou esconde de novo um bloco da ficha. Só da interface: é spoiler, não descoberta. */
export const peekNpc = (info: BackendInfo, id: number, block: NpcBlock, peeked: boolean) =>
  request<{ npc: NpcSheet }>(info, `${CURRENT}/npcs/${id}/peek`, { method: "POST", body: { block, peeked } });

/** Registra a abertura do Diário: a referência da marca "novo" passa a ser a abertura anterior. */
export const openDiary = (info: BackendInfo) => request<DiaryOpened>(info, `${CURRENT}/diary/open`, { method: "POST" });

export const fetchKnowledge = (info: BackendInfo) => request<{ subjects: KnowledgeGroup[] }>(info, `${CURRENT}/knowledge`);

export const fetchNotes = (info: BackendInfo) => request<{ notes: DiaryNote[] }>(info, `${CURRENT}/notes`);

export const createNote = (info: BackendInfo, text: string, npcId: number | null = null) =>
  request<{ note: DiaryNote }>(info, `${CURRENT}/notes`, { method: "POST", body: { text, npc_id: npcId } });

export const updateNote = (info: BackendInfo, id: number, text: string) =>
  request<{ note: DiaryNote }>(info, `${CURRENT}/notes/${id}`, { method: "PATCH", body: { text } });

export const deleteNote = (info: BackendInfo, id: number) =>
  request<{ deleted: number }>(info, `${CURRENT}/notes/${id}`, { method: "DELETE" });
