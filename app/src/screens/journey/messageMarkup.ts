/**
 * Marcas do texto do chat (docs/ui-ux/09-tela-da-jornada.md, item 2.10): `"fala"` e `*ação*`;
 * o resto é narração. Módulo puro: recebe o texto **original** (o gravado, com as marcas) e
 * devolve trechos de texto simples, que a interface põe em elementos React (o texto nunca é
 * interpretado como HTML; o React escapa tudo). A formatação é só visual: copiar, regenerar,
 * continuar, o motor e o contexto continuam com o texto original.
 *
 * - **Fala** aparece com travessão, sem aspas: o travessão abre a fala e só a fecha quando
 *   ainda há texto depois dela no mesmo parágrafo (o ponto final antes do travessão de
 *   fechamento sai, como na escrita de diálogos: `"Tu é feio." Em seguida` vira
 *   `— Tu é feio — Em seguida`).
 * - **Ação** aparece sem os asteriscos.
 * - **Sem marca**: narração nas mensagens do Narrador; nas do jogador, conta como ação.
 * - Marca ainda não fechada (durante o streaming), par vazio, só com espaços, aninhado ou
 *   desbalanceado: fica como texto comum, sem erro. Pares são tomados da esquerda para a
 *   direita; dentro de uma marca, a outra não é interpretada.
 * - Pensamento não é um tipo de texto do chat: não há marca para ele.
 *
 * O serviço conta as falas e ações com as mesmas regras (`backend/henduran/narrative/improve.py`).
 */

export type SegmentKind = "narracao" | "fala" | "acao";

export interface Segment {
  kind: SegmentKind;
  /** Texto a mostrar (sem as marcas; na fala, já com os travessões). */
  text: string;
}

export type MarkupRole = "narrador" | "jogador";

/** Fala reta ou curva, ou ação com um ou dois asteriscos (o `**negrito**` de Markdown também vira ação). */
const MARK = /"([^"]*)"|“([^”]*)”|\*{1,2}([^*]*)\*{1,2}/g;

/** Parágrafos do texto: separados por linha em branco (a quebra simples fica dentro do parágrafo). */
export function splitParagraphs(text: string): string[] {
  const parts = text.split(/\n{2,}/).map((p) => p.trim());
  return parts.filter((p, i) => p.length > 0 || i === 0);
}

/** Ponto final (não reticências), vírgula ou ponto e vírgula antes do travessão de fechamento. */
function dropClosingPunctuation(speech: string): string {
  return speech.replace(/(?<!\.)[.,;]$/, "");
}

/** Pedaço de um parágrafo como foi escrito: texto sem marca, fala ou ação (com as marcas em `raw`). */
export interface MarkToken {
  kind: "texto" | "fala" | "acao";
  /** Texto original, com as marcas. */
  raw: string;
  /** Conteúdo sem as marcas (no texto, igual a `raw`). */
  inner: string;
}

/**
 * Pedaços de um parágrafo, na ordem: marcas válidas viram `fala` ou `acao`; o resto (inclusive
 * par vazio e marca aberta) é `texto`. Juntar os `raw` devolve o parágrafo.
 */
export function tokenizeParagraph(paragraph: string): MarkToken[] {
  const out: MarkToken[] = [];
  const text = (raw: string) => {
    if (!raw) return;
    const last = out[out.length - 1];
    if (last && last.kind === "texto") {
      last.raw += raw;
      last.inner += raw;
    } else out.push({ kind: "texto", raw, inner: raw });
  };
  let at = 0;
  MARK.lastIndex = 0;
  for (let m = MARK.exec(paragraph); m; m = MARK.exec(paragraph)) {
    const [whole, straight, curly, action] = m;
    const inner = straight ?? curly ?? action ?? "";
    if (!inner.trim()) continue; // par vazio: fica como texto comum
    text(paragraph.slice(at, m.index));
    at = m.index + whole.length;
    out.push({ kind: action !== undefined ? "acao" : "fala", raw: whole, inner: inner.trim() });
  }
  text(paragraph.slice(at));
  return out;
}

/** Trechos de um parágrafo. Trechos vizinhos do mesmo tipo são unidos. */
export function parseParagraph(paragraph: string, role: MarkupRole): Segment[] {
  const plain: SegmentKind = role === "jogador" ? "acao" : "narracao";
  const out: Segment[] = [];
  const push = (kind: SegmentKind, text: string) => {
    if (!text) return;
    const last = out[out.length - 1];
    if (last && last.kind === kind) last.text += text;
    else out.push({ kind, text });
  };

  const tokens = tokenizeParagraph(paragraph);
  tokens.forEach((t, i) => {
    if (t.kind === "texto") push(plain, t.raw);
    else if (t.kind === "acao") push("acao", t.inner);
    else {
      const more = tokens.slice(i + 1).some((n) => n.raw.trim().length > 0);
      push("fala", more ? `— ${dropClosingPunctuation(t.inner)} —` : `— ${t.inner}`);
    }
  });
  return out;
}

/** Parágrafos do texto, já em trechos. */
export function parseMarkup(text: string, role: MarkupRole): Segment[][] {
  return splitParagraphs(text).map((p) => parseParagraph(p, role));
}
