/**
 * Leitura da resposta da Cena por trechos (docs/ui-ux/09-tela-da-jornada.md, item 2.12).
 * Módulo puro: divide o texto **original** da resposta do Narrador em trechos de uma só voz,
 * para a interface mostrar um de cada vez. É só apresentação: o texto gravado, copiado,
 * regenerado e o que o motor recebe não mudam.
 *
 * - **Voz:** o Narrador, um personagem com nome (prefixo `Nome:` antes de uma fala ou ação, no
 *   começo de um parágrafo que tem fala) ou um personagem sem nome. A fala (`"…"` ou aspas curvas) tem a voz do
 *   personagem; o texto sem marca e a `*ação*`, a do Narrador.
 * - **Narração curta colada a uma fala** (até 60 caracteres, antes ou depois dela, no mesmo
 *   parágrafo) fica com a fala, para não picotar o diálogo.
 * - **Parágrafos seguidos da mesma voz** formam um só trecho (cada um continua um parágrafo).
 * - **Narração longa:** o trecho do Narrador se fecha quando já passou de `SEGMENT_NARRATOR_MAX`
 *   caracteres e vem outro parágrafo; o corte é sempre entre parágrafos (um parágrafo nunca é
 *   dividido) e falas de personagem não são divididas por tamanho.
 * - **Pronto:** durante a geração, um trecho só está pronto quando todos os parágrafos de que ele
 *   depende chegaram: quando já há um parágrafo completo depois dele com outra voz, quando é
 *   narração que atingiu o limite e o parágrafo seguinte começou a chegar, ou quando a resposta
 *   termina.
 *
 * As marcas são lidas pelas mesmas regras de `messageMarkup.ts`.
 */

import { parseParagraph, tokenizeParagraph, type Segment } from "./messageMarkup";

export type Voice = { kind: "narrador" } | { kind: "personagem"; name: string | null };

export interface ReadingSegment {
  voice: Voice;
  /** Parágrafos do trecho, com as marcas e sem o prefixo `Nome:`. */
  paragraphs: string[];
}

export interface ReadingSplit {
  segments: ReadingSegment[];
  /** Quantos trechos, do começo, já estão prontos para ler. */
  ready: number;
}

/** Até quantos caracteres a narração colada a uma fala fica com ela. */
export const SHORT_NARRATION = 60;

/**
 * Narração longa: um trecho do Narrador se fecha quando já passou deste tamanho (em caracteres) e
 * vem outro parágrafo. Um parágrafo nunca é dividido; falas de personagem não são divididas.
 */
export const SEGMENT_NARRATOR_MAX = 400;

/** `Nome:` no começo do parágrafo, antes de uma fala ou ação. */
const SPEAKER_PREFIX = /^([A-ZÀ-Ý][\wÀ-ÿ-]{1,24}):\s+(?=["“*])/;

const NARRADOR: Voice = { kind: "narrador" };

export function sameVoice(a: Voice, b: Voice): boolean {
  if (a.kind === "narrador" || b.kind === "narrador") return a.kind === b.kind;
  return a.name === b.name;
}

/** Quem fala, para o nome acessível do botão Continuar ("A seguir: …"). */
export function voiceWho(voice: Voice): string {
  if (voice.kind === "narrador") return "o Narrador";
  return voice.name ?? "um personagem";
}

/** Unidades de uma só voz de um parágrafo (texto com marcas, já sem o prefixo `Nome:`). */
export function voiceUnits(paragraph: string): { voice: Voice; text: string }[] {
  let name: string | null = null;
  let tokens = tokenizeParagraph(paragraph);
  // O prefixo só vale quando há fala depois dele; sem fala, o nome fica no texto do Narrador.
  const prefix = SPEAKER_PREFIX.exec(paragraph);
  if (prefix) {
    const rest = tokenizeParagraph(paragraph.slice(prefix[0].length));
    if (rest.some((t) => t.kind === "fala")) {
      name = prefix[1]!;
      tokens = rest;
    }
  }
  const speaker: Voice = { kind: "personagem", name };
  const voices = tokens.map((t) => (t.kind === "fala" ? speaker : NARRADOR));
  tokens.forEach((t, i) => {
    if (t.kind === "fala" || t.raw.trim().length > SHORT_NARRATION) return;
    if (tokens[i - 1]?.kind === "fala") voices[i] = voices[i - 1]!;
    else if (tokens[i + 1]?.kind === "fala") voices[i] = voices[i + 1]!;
  });
  const units: { voice: Voice; text: string }[] = [];
  tokens.forEach((t, i) => {
    const last = units[units.length - 1];
    if (last && sameVoice(last.voice, voices[i]!)) last.text += t.raw;
    else units.push({ voice: voices[i]!, text: t.raw });
  });
  return units.map((u) => ({ ...u, text: u.text.trim() })).filter((u) => u.text.length > 0);
}

/**
 * Trechos da resposta. `done` diz se a resposta terminou (concluída, interrompida ou cortada);
 * enquanto não termina, o parágrafo ainda chegando (depois da última linha em branco) fica de fora.
 */
export function splitReading(text: string, done: boolean): ReadingSplit {
  const parts = text.split(/\n{2,}/);
  const complete = (done ? parts : parts.slice(0, -1)).map((p) => p.trim()).filter((p) => p.length > 0);
  const segments: ReadingSegment[] = [];
  /** Caracteres do último trecho (para fechar a narração longa). */
  let length = 0;
  const full = (segment: ReadingSegment) => segment.voice.kind === "narrador" && length >= SEGMENT_NARRATOR_MAX;
  complete.forEach((paragraph) =>
    voiceUnits(paragraph).forEach((unit) => {
      const last = segments[segments.length - 1];
      if (last && sameVoice(last.voice, unit.voice) && !full(last)) {
        last.paragraphs.push(unit.text);
        length += unit.text.length;
      } else {
        segments.push({ voice: unit.voice, paragraphs: [unit.text] });
        length = unit.text.length;
      }
    }),
  );
  if (done) return { segments, ready: segments.length };
  // O último trecho ainda pode crescer, a não ser que seja narração que já passou do limite e o
  // parágrafo seguinte já começou a chegar (ele vai abrir outro trecho).
  const last = segments[segments.length - 1];
  const next = (parts[parts.length - 1] ?? "").trim().length > 0;
  const closed = last !== undefined && full(last) && next;
  return { segments, ready: Math.max(0, segments.length - (closed ? 0 : 1)) };
}

/** Parágrafo de um trecho como a interface mostra: o rótulo de quem fala (só no primeiro) e as partes formatadas. */
export interface ReadingParagraph {
  label: string | null;
  runs: Segment[];
}

export function readingParagraphs(segment: ReadingSegment): ReadingParagraph[] {
  const name = segment.voice.kind === "personagem" ? segment.voice.name : null;
  return segment.paragraphs.map((p, j) => ({ label: j === 0 ? name : null, runs: parseParagraph(p, "narrador") }));
}

/** Caracteres visíveis do trecho (sem o rótulo), para a escrita letra a letra. */
export function visibleLength(paragraphs: ReadingParagraph[]): number {
  return paragraphs.reduce((sum, p) => sum + p.runs.reduce((s, r) => s + r.text.length, 0), 0);
}

/** Duração da escrita do trecho: cerca de 16 ms por caractere, entre 0,7 s e 2,8 s. */
export function typingDuration(chars: number): number {
  return Math.min(2800, Math.max(700, chars * 16));
}
