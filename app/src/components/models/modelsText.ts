/** Textos e utilitários da tela Modelos (docs/ui-ux/14-modelos.md). */

/** Nota de qualidade por quantização (protótipo aprovado `docs/ui-ux/prototipos/modelos.html`). */
export const QUALITY_NOTE: Record<string, string> = {
  Q2_K: "Qualidade baixa. Só se não couber outra.",
  Q3_K_M: "Qualidade razoável, bem leve.",
  Q4_K_M: "Bom equilíbrio. A escolha mais comum.",
  Q5_K_M: "Qualidade alta, um pouco maior.",
  Q6_K: "Qualidade muito alta, grande.",
  Q8_0: "Quase sem perda, o maior.",
};

/** Quantização marcada como Recomendado nos arquivos de um repositório. */
export const RECOMMENDED_QUANT = "Q4_K_M";

export function qualityNote(quant: string | null | undefined): string | null {
  if (!quant) return null;
  const note = QUALITY_NOTE[quant.toUpperCase()];
  return note ? `${quant.toUpperCase()}: ${note}` : null;
}

/** Texto para comparar na busca: sem acentos, hífens, espaços nem caixa. */
export function normalizeSearch(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]/g, "");
}

/** Nome do modelo para exibir (sem a extensão `.gguf`). */
export function displayName(name: string): string {
  return name.replace(/\.gguf$/i, "");
}

/** Nome curto para a pílula do Narrador: sem `.gguf` e sem a quantização no fim (ela aparece ao lado). */
export function shortModelName(name: string, quant: string | null | undefined): string {
  const base = displayName(name);
  if (!quant) return base;
  const escaped = quant.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const short = base.replace(new RegExp(`[-_. ]${escaped}$`, "i"), "");
  return short || base;
}

/** Nome curto da placa de vídeo para a pílula do PC ("NVIDIA GeForce RTX 3060" vira "RTX 3060"). */
export function shortGpuName(name: string): string {
  const clean = name.replace(/\s*\((?:R|TM)\)/gi, "").replace(/\s+/g, " ").trim();
  const match =
    /^(?:NVIDIA )?GeForce (.+)$/i.exec(clean) ?? /^(?:AMD )?Radeon (RX .+)$/i.exec(clean) ?? /^Intel (Arc .+)$/i.exec(clean);
  return match?.[1] ?? clean;
}

export function describe(error: unknown): string {
  return error instanceof Error && error.message ? error.message : "falha desconhecida";
}

export function plural(n: number, one: string, many: string): string {
  return `${n.toLocaleString("pt-BR")} ${n === 1 ? one : many}`;
}

/** Contextos oferecidos no diálogo Carregar (4.096 a 32.768 tokens). */
export const CONTEXT_OPTIONS = [4096, 8192, 16384, 32768] as const;

/* ------------------------------------------------------------------ Skills */

/** Texto de abertura da aba Skills (protótipo aprovado). */
export const SKILLS_NOTE =
  "Skills são instruções de texto (pastas com SKILL.md) que orientam o Narrador. Scripts e outros arquivos executáveis nunca são executados.";

/** Origem e licenças do acervo (fica na dica do cartão Skills ativas e importadas). */
export const SKILLS_LICENSE_NOTE = "O acervo do sistema vem do Caliope; as licenças de cada skill são mostradas e preservadas.";

/** Endereço do diretório skills.sh (o app não abre o navegador; o jogador copia o endereço). */
export const SKILLS_SH_URL = "https://skills.sh";

/** Rótulo da origem no cartão: "Do sistema · Caliope" ou "Importada · …". */
export function skillOriginLabel(source: "sistema" | "importada", kind?: string): string {
  if (source === "sistema") return "Do sistema · Caliope";
  if (kind === "github") return "Importada · GitHub";
  if (kind === "pasta") return "Importada · pasta local";
  return "Importada";
}

/** Licença para exibir ou `null` quando a skill não informa nenhuma. */
export function skillLicense(license: string | null, source?: string | null): string | null {
  if (!license) return null;
  return source === "repositorio" ? `${license} (do repositório)` : license;
}

/** Busca por palavras: cada palavra da busca precisa aparecer (sem acentos, hífens nem caixa). */
export function matchesWords(text: string, query: string): boolean {
  const target = normalizeSearch(text);
  return query
    .split(/\s+/)
    .map(normalizeSearch)
    .filter(Boolean)
    .every((word) => target.includes(word));
}
