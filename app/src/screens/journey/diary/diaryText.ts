/**
 * Textos e regras de apresentação do Diário (09-tela-da-jornada.md, item 2.9). Só apresentação:
 * nenhum valor de regra mora aqui.
 *
 * Nome desconhecido: enquanto o serviço não devolve `name`, tudo usa o identificador curto em
 * minúscula ("jovem pastora"), com "desconhecido" de reserva e " · Cena N" quando o identificador
 * ainda se repete entre os NPCs sem nome. O nome não descoberto nunca chega à interface.
 */
import type { KnowledgeOrigin, NpcArticle, NpcBlock, NpcCard } from "../../../api/diary";
import type { PixelIconName } from "../../../ui";

export type DiaryTab = "sei" | "npcs" | "notas";
export type GroupBy = "assunto" | "cena" | "pessoa";
export type OriginFilter = "todas" | KnowledgeOrigin;
export type PeopleFilter = "todos" | "nesta_cena" | "fora_da_cena";

export const FALLBACK_ALIAS = "desconhecido";

export const ORIGIN_LABEL: Record<KnowledgeOrigin, string> = { viu: "viu", "ouviu dizer": "ouviu dizer", suspeita: "suspeita" };
export const ORIGIN_ICON: Record<KnowledgeOrigin, PixelIconName> = { viu: "eye", "ouviu dizer": "ear", suspeita: "question" };
export const ORIGIN_CLASS: Record<KnowledgeOrigin, string> = { viu: "viu", "ouviu dizer": "ouviu", suspeita: "suspeita" };

export const BLOCK_TITLE: Record<NpcBlock, string> = { personalidade: "Personalidade e voz", motivacoes: "Motivações", segredo: "Segredo" };
export const BLOCK_WHAT: Record<NpcBlock, string> = {
  personalidade: "a personalidade e a voz",
  motivacoes: "as motivações",
  segredo: "o segredo",
};
/** Dica de como cada página em branco se preenche. */
export const GAP_HINT: Record<NpcBlock, string> = {
  personalidade: "Aparece quando a Cena mostrar como fala e se comporta.",
  motivacoes: "Aparece quando a Cena mostrar o que quer ou o que teme.",
  segredo: "Se houver um, aparece quando a história o revelar.",
};

export const ATTITUDE_LABEL: Record<string, string> = { cordial: "Cordial", neutra: "Neutra", desconfiada: "Desconfiada" };
export const attitudeText = (attitude: string) => ATTITUDE_LABEL[attitude] ?? attitude;

export const capitalize = (text: string) => (text ? text.charAt(0).toUpperCase() + text.slice(1) : text);
export const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
/** "visto" ou "vista", pelo artigo do NPC. */
export const seen = (article: NpcArticle | undefined) => (article === "a" ? "vista" : "visto");

/** Quem tem nome e identificador (cartão, ficha ou pessoa de um registro). */
export interface Nameable {
  id: number;
  name: string | null;
  alias: string | null;
  article: NpcArticle;
}

export interface Namer {
  /** A personagem já sabe o nome. */
  known: (n: Nameable) => boolean;
  /** O identificador como aparece: minúscula, reserva "desconhecido" e " · Cena N" se ainda repete. */
  alias: (n: Nameable) => string;
  /** O nome, ou o identificador. */
  label: (n: Nameable) => string;
  /** "de Nessa", "da jovem pastora", "do homem de capa cinzenta". */
  of: (n: Nameable) => string;
  /** "Nessa" ou "a jovem pastora" (no meio da frase). */
  withArticle: (n: Nameable) => string;
  /** Nome acessível: "jovem pastora (nome desconhecido)". */
  a11y: (n: Nameable) => string;
}

const aliasBase = (n: Pick<Nameable, "alias">) => (n.alias?.trim() || FALLBACK_ALIAS).toLowerCase();
const hasName = (n: Pick<Nameable, "name">) => typeof n.name === "string" && n.name.trim() !== "";

/** Regras de nome do Diário sobre a lista de Conhecidos (a repetição de identificador é medida nela). */
export function makeNamer(cards: readonly NpcCard[]): Namer {
  const counts = new Map<string, number>();
  for (const c of cards) if (!hasName(c)) counts.set(aliasBase(c), (counts.get(aliasBase(c)) ?? 0) + 1);
  const byId = new Map(cards.map((c) => [c.id, c]));
  const alias = (n: Nameable) => {
    const base = aliasBase(n);
    if (hasName(n) || (counts.get(base) ?? 0) < 2) return base;
    const scene = byId.get(n.id)?.origin_scene_number;
    return scene != null ? `${base} · Cena ${scene}` : base;
  };
  const label = (n: Nameable) => (hasName(n) ? n.name!.trim() : alias(n));
  return {
    known: hasName,
    alias,
    label,
    of: (n) => (hasName(n) ? `de ${label(n)}` : `${n.article === "a" ? "da" : "do"} ${alias(n)}`),
    withArticle: (n) => (hasName(n) ? label(n) : `${n.article === "a" ? "a" : "o"} ${alias(n)}`),
    a11y: (n) => (hasName(n) ? label(n) : `${alias(n)} (nome desconhecido)`),
  };
}

/** Cena por extenso: "Cena 3, A carta da garça" (sem título, só "Cena 3"). */
export function sceneText(number: number | null | undefined, id: number | null | undefined, titles: ReadonlyMap<number, string>): string | null {
  if (number == null) return null;
  const title = id != null ? titles.get(id) : undefined;
  return title ? `Cena ${number}, ${title}` : `Cena ${number}`;
}

/* ------------------------------------------------------------------ busca */

/** Texto dobrado para a busca: minúsculas e sem acentos, com o mesmo comprimento (um caractere por caractere). */
export function fold(text: string): string {
  let out = "";
  for (const ch of text) {
    const base = ch.normalize("NFD").charAt(0).toLowerCase().charAt(0);
    out += ch.length === 1 ? base || ch : ch;
  }
  return out;
}

export const matches = (text: string | null | undefined, query: string) => {
  const q = fold(query.trim());
  return !!q && !!text && fold(text).includes(q);
};

/** Trechos de `text` com as ocorrências de `query` marcadas (para o destaque `<mark>`). */
export function highlightParts(text: string, query: string): { text: string; hit: boolean }[] {
  const q = fold(query.trim());
  if (!q || !text) return [{ text, hit: false }];
  const folded = fold(text);
  if (folded.length !== text.length) return [{ text, hit: false }];
  const parts: { text: string; hit: boolean }[] = [];
  let at = 0;
  for (let j = folded.indexOf(q); j !== -1; j = folded.indexOf(q, at)) {
    if (j > at) parts.push({ text: text.slice(at, j), hit: false });
    parts.push({ text: text.slice(j, j + q.length), hit: true });
    at = j + q.length;
  }
  if (at < text.length) parts.push({ text: text.slice(at), hit: false });
  return parts;
}
