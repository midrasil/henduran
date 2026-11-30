/**
 * Cliente das rotas do Diário (backend/README.md, "API"; ADR-078, item 6; 09-tela-da-jornada.md, item 2.9):
 * NPCs que conheço (lista e ficha), "O que sei", espiar blocos da ficha e anotações.
 *
 * A ficha vem inteira do serviço, com `discovered` (blocos que a personagem já descobriu na história)
 * e `peeked` (blocos que o jogador espiou no Diário). Quem esconde o que não foi descoberto é a
 * interface; espiar não muda o que a personagem sabe.
 */
import type { BackendInfo } from "./backend";
import { request } from "./engine";

const CURRENT = "/journeys/current";

export type NpcBlock = "personalidade" | "motivacoes" | "segredo";
export const NPC_BLOCKS: NpcBlock[] = ["personalidade", "motivacoes", "segredo"];
export type KnowledgeOrigin = "viu" | "ouviu dizer" | "suspeita";
export type NpcFilter = "todos" | "nesta_cena" | "fora_da_cena";

export interface NpcDiscovery {
  block: NpcBlock;
  scene_id: number | null;
  scene_number: number | null;
  created_at: string;
}

export interface NpcCard {
  id: number;
  name: string;
  role: string;
  gender: string;
  age: string;
  attitude: string;
  home_place_id: string | null;
  home_place_name: string | null;
  in_scene: boolean;
  last_seen_scene_id: number | null;
  last_seen_at: string | null;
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
  notes: DiaryNote[];
}

export interface KnowledgeItem {
  id: number;
  text: string;
  origin: KnowledgeOrigin;
  scene_id: number | null;
  scene_number: number | null;
  corrected: boolean;
  created_at: string;
}

export interface KnowledgeGroup {
  subject: string;
  items: KnowledgeItem[];
}

export const fetchNpcs = (info: BackendInfo, filter: NpcFilter = "todos") =>
  request<{ filter: NpcFilter; npcs: NpcCard[] }>(info, `${CURRENT}/npcs?filter=${encodeURIComponent(filter)}`);

export const fetchNpc = (info: BackendInfo, id: number) => request<{ npc: NpcSheet }>(info, `${CURRENT}/npcs/${id}`);

/** Espia (`peeked` verdadeiro) ou esconde de novo um bloco da ficha. Só da interface: é spoiler, não descoberta. */
export const peekNpc = (info: BackendInfo, id: number, block: NpcBlock, peeked: boolean) =>
  request<{ npc: NpcSheet }>(info, `${CURRENT}/npcs/${id}/peek`, { method: "POST", body: { block, peeked } });

export const fetchKnowledge = (info: BackendInfo) => request<{ subjects: KnowledgeGroup[] }>(info, `${CURRENT}/knowledge`);

export const fetchNotes = (info: BackendInfo) => request<{ notes: DiaryNote[] }>(info, `${CURRENT}/notes`);

export const createNote = (info: BackendInfo, text: string, npcId: number | null = null) =>
  request<{ note: DiaryNote }>(info, `${CURRENT}/notes`, { method: "POST", body: { text, npc_id: npcId } });

export const updateNote = (info: BackendInfo, id: number, text: string) =>
  request<{ note: DiaryNote }>(info, `${CURRENT}/notes/${id}`, { method: "PATCH", body: { text } });

export const deleteNote = (info: BackendInfo, id: number) =>
  request<{ deleted: number }>(info, `${CURRENT}/notes/${id}`, { method: "DELETE" });
