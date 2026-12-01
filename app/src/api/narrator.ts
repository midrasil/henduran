import type { BackendInfo } from "./backend";
import { request } from "./engine";

/** Provedores por CLI (ADR-081). */
export type CliName = "cli-claude" | "cli-opencode" | "cli-codex";
export type NarratorProviderName = "local" | CliName;
export type WelcomeGuideState = "pulado" | "concluido" | null;

export const CLI_NAMES: CliName[] = ["cli-claude", "cli-opencode", "cli-codex"];

/** Escolha de onde o Narrador roda (`GET /narrator`; docs/ui-ux/14-modelos.md, seção 13). */
export interface NarratorState {
  active: string;
  label: string | null;
  /** `true` quando a variável HENDURAN_PROVIDER fixa o provedor (desenvolvimento e testes). */
  locked: boolean;
  cli_privacy_ack: boolean;
  welcome_guide: WelcomeGuideState;
  models: Record<CliName, { model: string | null; agent_model: string | null }>;
}

/** Estado de um CLI, consultado sem gastar cota (`GET /narrator/cli`). */
export interface CliStatus {
  name: CliName;
  title: string;
  /** Comando procurado (`claude`, `opencode`, `codex`). */
  command: string;
  installed: boolean;
  version: string | null;
  logged_in: boolean | null;
  /** Descrição da conta sem dados pessoais (por exemplo "assinatura Claude Pro" ou "conta ChatGPT"). */
  account: string | null;
  ready: boolean;
  code: string | null;
  message: string | null;
  models: string[];
  in_use: boolean;
}

export type CliStatuses = Record<CliName, CliStatus>;

export interface CliTestResult {
  provider: CliName;
  model: string | null;
  ok: boolean;
  seconds: number;
  reply?: string;
  code?: string;
  message?: string;
}

/** Textos fixos de cada CLI. Endereços oficiais a confirmar pelo responsável (14-modelos.md, seção 14). */
export const CLI_INFO: Record<CliName, { name: string; bin: string; login: string; site: string; about: string; modelHint: string }> = {
  "cli-claude": {
    name: "Claude Code",
    bin: "claude",
    login: "claude",
    site: "https://claude.com/claude-code",
    about: "Da Anthropic. Usa a sua assinatura do Claude.",
    modelHint: "sonnet, opus ou haiku (o que a sua assinatura permitir).",
  },
  "cli-opencode": {
    name: "OpenCode",
    bin: "opencode",
    login: "opencode auth login",
    site: "https://opencode.ai",
    about: "De código aberto. Usa os provedores e as contas configurados nele.",
    modelHint: "No formato provedor/modelo, como aparece no OpenCode. Alguns modelos não estão na sua conta: use Testar conexão.",
  },
  "cli-codex": {
    name: "Codex",
    bin: "codex",
    login: "codex login",
    site: "https://developers.openai.com/codex/cli",
    about: "Da OpenAI. Usa a sua conta do ChatGPT.",
    modelHint: "Um modelo da lista do Codex, como gpt-5.6-sol. Vazio usa o primeiro da lista; use Testar conexão.",
  },
};

export const isCli = (name: string | null | undefined): name is CliName => CLI_NAMES.includes(name as CliName);

export const fetchNarrator = (info: BackendInfo) => request<NarratorState>(info, "/narrator");

export const fetchCliStatus = (info: BackendInfo, refresh = false) =>
  request<CliStatuses>(info, `/narrator/cli${refresh ? "?refresh=true" : ""}`);

export const switchNarrator = (
  info: BackendInfo,
  provider: NarratorProviderName,
  models: { model?: string | null; agent_model?: string | null } = {},
) => request<NarratorState>(info, "/narrator", { method: "POST", body: { provider, ...models } });

export const testCli = (info: BackendInfo, provider: CliName, model: string | null) =>
  request<CliTestResult>(info, "/narrator/test", { method: "POST", body: { provider, model } });

export const setNarratorPreferences = (
  info: BackendInfo,
  prefs: { cli_privacy_ack?: boolean; welcome_guide?: "pendente" | "pulado" | "concluido" },
) => request<NarratorState>(info, "/narrator/preferences", { method: "POST", body: prefs });

/** "Respondeu em 6,1 s com sonnet." */
export function testText(result: CliTestResult): string {
  const secs = result.seconds.toLocaleString("pt-BR", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
  if (result.ok) return `Respondeu em ${secs} s com ${result.model ?? "o modelo padrão"}.`;
  return `Não respondeu: ${result.message ?? "erro desconhecido"}`;
}

/** Estado curto de um CLI para listas e etiquetas. */
export function cliStateText(status: CliStatus | null | undefined): string {
  if (!status) return "Conferindo…";
  if (!status.installed) return "Não encontrado";
  if (status.code === "cli_outdated") return "Versão antiga";
  if (status.logged_in === false) return "Sem login";
  if (!status.ready) return "Com problema";
  return status.logged_in ? "Com login" : "Pronto";
}
