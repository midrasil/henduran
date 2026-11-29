import type { BackendInfo } from "./backend";
import { request } from "./engine";

/** Origem de uma skill: o acervo do sistema (Caliope) ou importada pelo jogador. */
export type SkillSource = "sistema" | "importada";

/** Origem detalhada (`kind`: `caliope`, `github` ou `pasta`). Textos vêm de fora: só exibir como texto. */
export interface SkillOrigin {
  kind: "caliope" | "github" | "pasta" | "desconhecida";
  repo?: string;
  owner?: string;
  commit?: string;
  path?: string;
  url?: string;
  imported_at?: string;
}

export interface SkillSummary {
  /** `sistema/<pasta>` ou `importada/<pasta>`. */
  id: string;
  source: SkillSource;
  folder: string;
  name: string;
  description: string;
  /** Licença declarada (na skill, num arquivo LICENSE ou no repositório); `null` = sem licença informada. */
  license: string | null;
  license_source: "skill" | "arquivo" | "repositorio" | null;
  adult: boolean;
  enabled: boolean;
  tags: string[];
  origin: SkillOrigin;
  size: number;
  readable: boolean;
}

export interface SkillsResponse {
  skills: SkillSummary[];
  counts: { total: number; active: number; system: number; imported: number; adult: number };
  /** Cada Cena usa até este número de skills ativas (ADR-078, item 7). */
  max_active: number;
}

/** Arquivo da skill: `texto` (lido como instrução) ou `ignorado` (com o motivo; scripts nunca são executados). */
export interface SkillFile {
  path: string;
  size: number;
  status: "texto" | "ignorado";
  reason: string | null;
  /** Ignorado na importação: não está no disco. */
  absent?: boolean;
}

export interface SkillDetail extends SkillSummary {
  skill_md: string;
  files: SkillFile[];
  files_truncated: boolean;
  version: string | null;
  author: string | null;
  homepage: string | null;
  removable: boolean;
  warning?: string;
}

/** Skill encontrada na prévia da importação (ainda não importada). */
export interface SkillCandidate {
  /** Pasta da skill dentro do repositório ou da pasta escolhida (`""` = a raiz). */
  path: string;
  folder: string;
  name: string;
  description: string;
  license: string | null;
  license_source: SkillSummary["license_source"];
  adult: boolean;
  skill_md: string;
  skill_md_sha256: string;
  files: SkillFile[];
  text_bytes: number;
  /** Já existe uma skill importada com este nome de pasta. */
  exists: boolean;
}

export interface SkillPreview {
  source:
    | { kind: "github"; owner: string; repo: string; ref: string; path: string; skills: string[]; commit: string; url: string; license: string | null }
    | { kind: "pasta"; path: string };
  skills: SkillCandidate[];
  /** Skills além do limite da prévia. */
  more: number;
  /** A árvore do repositório veio incompleta. */
  truncated: boolean;
  /** Nomes pedidos (`--skill`) que não foram encontrados. */
  missing: string[];
  /** "pode não servir para narração" (só no GitHub). */
  warning: string | null;
}

export interface SkillToggleResult {
  id: string;
  enabled: boolean;
  active: number;
  max_active: number;
  over_limit: boolean;
}

const skillPath = (id: string) => {
  const [source = "", folder = ""] = id.split("/");
  return `/skills/${encodeURIComponent(source)}/${encodeURIComponent(folder)}`;
};

export const fetchSkills = (info: BackendInfo) => request<SkillsResponse>(info, "/skills");

export const fetchSkill = (info: BackendInfo, id: string) => request<SkillDetail>(info, skillPath(id));

export const setSkillEnabled = (info: BackendInfo, id: string, enabled: boolean) =>
  request<SkillToggleResult>(info, `${skillPath(id)}/enabled`, { method: "POST", body: { enabled } });

export const removeSkill = (info: BackendInfo, id: string) =>
  request<{ removed: string }>(info, skillPath(id), { method: "DELETE" });

/** Lê o texto colado (comando do skills.sh, link ou `dono/repositório`); o serviço nunca executa nada. */
export const previewGithubSkills = (info: BackendInfo, text: string) =>
  request<SkillPreview>(info, "/skills/import/github/preview", { method: "POST", body: { text } });

export const importGithubSkill = (
  info: BackendInfo,
  body: { owner: string; repo: string; commit: string; path: string; skill_md_sha256: string; trusted: boolean },
) => request<SkillDetail>(info, "/skills/import/github", { method: "POST", body });

export const previewFolderSkills = (info: BackendInfo, path: string) =>
  request<SkillPreview>(info, "/skills/import/folder/preview", { method: "POST", body: { path } });

export const importFolderSkill = (
  info: BackendInfo,
  body: { path: string; folder: string; skill_md_sha256: string; trusted: boolean },
) => request<SkillDetail>(info, "/skills/import/folder", { method: "POST", body });
