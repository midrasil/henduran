/**
 * Busca do Diário, no cliente, sobre o que o Diário já carregou (decisão do planejador, rodada 3):
 * os registros do "O que sei", o que é visível nas fichas (nome ou identificador, papel, primeira
 * impressão, aparência, onde costuma estar, atitude e os blocos **já descobertos**) e as anotações.
 * Nunca procura num bloco só espiado, e o nome não descoberto nem chega à interface.
 */
import type { DiaryNote, KnowledgeGroup, KnowledgeItem, NpcCard, NpcSheet } from "../../../api/diary";
import { attitudeText, matches, type Namer } from "./diaryText";

export interface NpcHit {
  card: NpcCard;
  /** O primeiro campo visível que contém o termo (aparece destacado no resultado). */
  snippet: string;
}

export interface SearchResults {
  npcs: NpcHit[];
  knowledge: KnowledgeItem[];
  notes: DiaryNote[];
  total: number;
}

/** O que a personagem pode ver de um NPC. */
export function visibleFields(card: NpcCard, sheet: NpcSheet | undefined, namer: Namer): string[] {
  const out = [namer.label(card), card.role, card.descriptor ?? "", card.home_place_name ?? "", attitudeText(card.attitude)];
  if (sheet) {
    out.push(sheet.appearance);
    const found = new Set(sheet.discovered.map((d) => d.block));
    if (found.has("personalidade")) out.push(...sheet.traits, sheet.voice, sheet.mannerisms, sheet.sample_line, sheet.never_would);
    if (found.has("motivacoes")) out.push(sheet.wants, sheet.fears);
    if (found.has("segredo")) out.push(sheet.secret);
  }
  return out.filter((t): t is string => typeof t === "string" && t.trim() !== "");
}

export function searchDiary(
  query: string,
  data: {
    cards: readonly NpcCard[];
    sheets: Readonly<Record<number, NpcSheet>>;
    knowledge: readonly KnowledgeGroup[];
    notes: readonly DiaryNote[];
    namer: Namer;
  },
): SearchResults {
  const npcs: NpcHit[] = [];
  for (const card of data.cards) {
    const hit = visibleFields(card, data.sheets[card.id], data.namer).find((t) => matches(t, query));
    if (hit) npcs.push({ card, snippet: hit });
  }
  const knowledge = data.knowledge.flatMap((g) => g.items.filter((k) => matches(k.text, query) || matches(g.subject, query)));
  const notes = [...data.notes].filter((n) => matches(n.text, query)).sort((a, b) => b.id - a.id);
  return { npcs, knowledge, notes, total: npcs.length + knowledge.length + notes.length };
}
