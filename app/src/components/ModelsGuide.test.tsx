/**
 * Guia de boas-vindas (docs/ui-ux/14-modelos.md, seção 14) e "Onde o Narrador roda" (seção 13).
 */
import { act, configure, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EngineStatus } from "../api/engine";
import type { CliName, CliStatus, CliStatuses, NarratorState } from "../api/narrator";
import { useEngineStatus } from "../hooks/useEngineStatus";
import { jsonResponse } from "../test/fakeFetch";
import { ModelsView } from "./ModelsView";

const info = { port: 5000, token: "t" };
const GB = 2 ** 30;
const HW_GPU = { gpus: [{ name: "NVIDIA GeForce RTX 3060", memory_bytes: 12 * GB }], ram_bytes: 32 * GB, cpu: "Ryzen", os: "Windows 11" };
const HW_CPU = { gpus: [], ram_bytes: 16 * GB, cpu: "Core i5", os: "Windows 11" };

const SUG_GPU = [
  { name: "Mag-Mell 12B", quant: "Q4_K_M", search: "Mag-Mell-R1", why: "Criativo e rápido.", gpu: true, min_vram_bytes: 12 * GB, license: null, source: "Caliope", repo: "bartowski/MN-12B-Mag-Mell-R1-GGUF", fit: "gpu" },
  { name: "Stheno 8B", quant: "Q4_K_M", search: "Stheno-v3.2", why: "Ótimo para 8 GB.", gpu: true, min_vram_bytes: 7.5 * GB, license: "cc-by-nc-4.0", source: "Caliope", repo: "bartowski/L3-8B-Stheno-v3.2-GGUF", size_bytes: 4920734240, fit: "gpu" },
  { name: "Gigante 70B", quant: "Q4_K_M", search: "Gigante", why: "Pesado.", gpu: true, min_vram_bytes: 40 * GB, license: null, source: "Caliope", repo: "x/Gigante-GGUF", size_bytes: 42 * GB, fit: "pesado_demais" },
];
const SUG_CPU = [{ name: "Llama 3.2 3B", quant: "Q4_K_M", search: "Llama-3.2-3B-Instruct-GGUF", why: "Roda no processador.", gpu: false, min_vram_bytes: 0, license: "llama3.2", source: "Caliope", repo: "bartowski/Llama-3.2-3B-Instruct-GGUF", size_bytes: 2019377696, fit: "cpu_lento" }];

const MODEL = { id: "m.gguf", name: "Mistral-Q4_K_M.gguf", size_bytes: 7 * GB, quant: "Q4_K_M", parts: 1, complete: true, fit: "gpu", active: false, source: "app", removable: true, hidden: false, options: { context_size: 4096, gpu_layers: "auto" } };

function engine(patch: Partial<EngineStatus> = {}): EngineStatus {
  return { state: "stopped", message: "", progress: 0, installed: false, version: null, variant: null, verified: null, active_model: null, active_model_name: null, log: "", provider: "local", ...patch };
}

function narrator(patch: Partial<NarratorState> = {}): NarratorState {
  return {
    active: "local",
    label: null,
    locked: false,
    cli_privacy_ack: false,
    welcome_guide: null,
    models: {
      "cli-claude": { model: null, agent_model: null },
      "cli-opencode": { model: null, agent_model: null },
      "cli-codex": { model: null, agent_model: null },
    },
    ...patch,
  };
}

const CLI_FAKE: Record<CliName, Pick<CliStatus, "title" | "command" | "version" | "account" | "models">> = {
  "cli-claude": { title: "Claude Code", command: "claude", version: "2.1.332", account: "assinatura Claude Pro", models: ["sonnet", "opus", "haiku"] },
  "cli-opencode": {
    title: "OpenCode",
    command: "opencode",
    version: "1.19.6",
    account: "provedores: opencode, openai",
    models: ["opencode/big-pickle", "openai/gpt-teste"],
  },
  "cli-codex": { title: "Codex", command: "codex", version: "0.170.0", account: "conta ChatGPT", models: ["gpt-5.6-sol", "gpt-5.6-luna"] },
};

function cliStatus(name: CliName, patch: Partial<CliStatus> = {}): CliStatus {
  return {
    name,
    ...CLI_FAKE[name],
    installed: true,
    logged_in: true,
    ready: true,
    code: null,
    message: null,
    in_use: false,
    ...patch,
  };
}

interface Setup {
  engines?: EngineStatus[];
  hardware?: typeof HW_GPU;
  suggestions?: unknown[];
  models?: unknown[];
  narratorState?: NarratorState;
  /** Uma lista por consulta de /narrator/cli (a última se repete). */
  clis?: CliStatuses[];
  extra?: (path: string, init: RequestInit, body: unknown) => Response | undefined;
}

function stub(setup: Setup = {}) {
  const engines = [...(setup.engines ?? [engine({ installed: true, version: "b6290", variant: "vulkan" })])];
  const clis = [...(setup.clis ?? [{ "cli-claude": cliStatus("cli-claude"), "cli-opencode": cliStatus("cli-opencode"), "cli-codex": cliStatus("cli-codex") }])];
  const state = { narrator: setup.narratorState ?? narrator(), engine: engines[0]! };
  const calls: { path: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const path = url.replace("http://127.0.0.1:5000", "");
      const method = init.method ?? "GET";
      const body = init.body ? JSON.parse(init.body as string) : undefined;
      calls.push({ path, method, body });
      const custom = setup.extra?.(path, init, body);
      if (custom) return custom;
      if (path === "/engine/status") {
        if (engines.length > 1) state.engine = engines.shift()!;
        else state.engine = engines[0] ?? state.engine;
        return jsonResponse(state.engine);
      }
      if (path === "/hardware") return jsonResponse(setup.hardware ?? HW_GPU);
      if (path === "/models") return jsonResponse({ models: setup.models ?? [], models_dir: "C:\\m", active: null });
      if (path === "/models/suggestions") return jsonResponse({ suggestions: setup.suggestions ?? SUG_GPU, search_terms: [] });
      if (path === "/hub/downloads") return jsonResponse({ downloads: [] });
      if (path === "/skills") return jsonResponse({ skills: [], counts: { total: 0, active: 0, system: 0, imported: 0, adult: 0 }, max_active: 3 });
      if (path.startsWith("/engine/release")) return jsonResponse({ tag: "b6290", variant: "vulkan", name: "llama.zip", url: "x", size: 40 * 2 ** 20, digest: null, verifiable: true });
      if (path === "/narrator" && method === "GET") return jsonResponse(state.narrator);
      if (path.startsWith("/narrator/cli")) return jsonResponse(clis.length > 1 ? clis.shift() : clis[0]);
      if (path === "/narrator/preferences") {
        const prefs = body as { cli_privacy_ack?: boolean; welcome_guide?: string };
        if (prefs.cli_privacy_ack !== undefined) state.narrator = { ...state.narrator, cli_privacy_ack: prefs.cli_privacy_ack };
        if (prefs.welcome_guide !== undefined)
          state.narrator = { ...state.narrator, welcome_guide: prefs.welcome_guide === "pendente" ? null : (prefs.welcome_guide as "pulado") };
        return jsonResponse(state.narrator);
      }
      if (path === "/narrator" && method === "POST") {
        const { provider, model, agent_model } = body as { provider: string; model?: string | null; agent_model?: string | null };
        state.narrator = { ...state.narrator, active: provider };
        const cli = provider.startsWith("cli-");
        const label = cli ? `${provider === "cli-claude" ? "Claude Code" : "OpenCode"} · ${model ?? "modelo padrão"}` : null;
        state.engine = { ...state.engine, provider, provider_label: label, provider_model: model ?? null, provider_agent_model: agent_model ?? null, ...(cli ? { state: "stopped" } : {}) };
        engines.splice(0, engines.length, state.engine);
        return jsonResponse(state.narrator);
      }
      if (path === "/narrator/test") {
        const { model } = body as { model: string | null };
        return jsonResponse({ provider: "cli-claude", model, ok: true, seconds: 6.1, reply: "ok" });
      }
      if (path.startsWith("/hub/repos/")) {
        return jsonResponse({ id: "bartowski/L3-8B-Stheno-v3.2-GGUF", author: "bartowski", name: "L3-8B-Stheno-v3.2-GGUF", revision: "x", license: "cc-by-nc-4.0", license_name: null, gated: false, private: false, restricted: false, files: [], free_bytes: 100 * GB });
      }
      if (path === "/models/folders") return jsonResponse({ folders: [{ path: "C:\\m", kind: "app", exists: true }] });
      if (path === "/models/scan") return jsonResponse({ found: [], searched: [], truncated: false });
      throw new Error(`rota inesperada: ${method} ${path}`);
    }),
  );
  return { calls, state };
}

function Harness({ copy, onBack }: { copy?: (text: string) => Promise<void>; onBack?: () => void }) {
  const status = useEngineStatus(info, 10);
  return (
    <ModelsView
      info={info}
      engine={status.status}
      engineError={status.error}
      onEngineChange={status.setStatus}
      refreshEngine={status.refresh}
      copyText={copy ?? (async () => undefined)}
      {...(onBack ? { onBackToJourney: onBack } : {})}
    />
  );
}

const posted = (calls: { path: string; method: string; body: unknown }[], path: string) =>
  calls.filter((c) => c.path === path && c.method === "POST").map((c) => c.body);

// Fluxos longos (vários passos com digitação): folga para máquinas carregadas.
vi.setConfig({ testTimeout: 20000 });
configure({ asyncUtilTimeout: 4000 });

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Guia de boas-vindas — primeira entrada", () => {
  it("dois cartões, o recomendado primeiro (placa que cabe as sugestões), CLIs detectados; seletor e Baixar o motor somem", async () => {
    stub({ engines: [engine()] });
    render(<Harness />);
    const title = await screen.findByRole("heading", { name: "Vamos dar uma voz ao Narrador" });
    expect(title).not.toHaveFocus(); // ao abrir a tela, o foco não é movido
    const local = screen.getByRole("region", { name: "Neste computador" });
    const cli = screen.getByRole("region", { name: "Por CLI" });
    expect(local).toHaveTextContent("Recomendado para este PC");
    expect(cli).not.toHaveTextContent("Recomendado para este PC");
    expect(local.compareDocumentPosition(cli) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(local).toHaveTextContent("Vantagem: Nada sai deste computador");
    expect(local).toHaveTextContent("Rápido com a sua placa de vídeo (12 GB)");
    await waitFor(() => expect(cli).toHaveTextContent("Claude Code: com login · OpenCode: com login"));
    expect(cli).toHaveTextContent("Atenção: O texto da Jornada sai deste computador");
    expect(screen.getByRole("button", { name: /Começar neste computador/ })).toHaveClass("btn--primary");
    expect(screen.getByRole("button", { name: /Começar por CLI/ })).not.toHaveClass("btn--primary");
    expect(screen.queryByRole("radiogroup", { name: "Onde o Narrador roda" })).not.toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Motor de IA" })).queryByRole("button", { name: "Baixar o motor" })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Skills" })).toBeEnabled();
  });

  it("sem sugestão que caiba na placa, recomenda Por CLI", async () => {
    stub({ hardware: HW_CPU, suggestions: SUG_CPU });
    render(<Harness />);
    const cli = await screen.findByRole("region", { name: "Por CLI" });
    await waitFor(() => expect(cli).toHaveTextContent("Recomendado para este PC"));
    const local = screen.getByRole("region", { name: "Neste computador" });
    expect(cli.compareDocumentPosition(local) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(local).toHaveTextContent("o modelo roda na CPU, devagar");
  });

  it("não volta sozinho depois de pulado: a tela normal tem o seletor e o botão para reabrir", async () => {
    stub({ narratorState: narrator({ welcome_guide: "pulado" }) });
    render(<Harness />);
    expect(await screen.findByRole("heading", { name: "Downloads" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Vamos dar uma voz ao Narrador" })).not.toBeInTheDocument();
    const runsw = await screen.findByRole("radiogroup", { name: "Onde o Narrador roda" });
    expect(within(runsw).getByRole("radio", { name: /Neste computador/ })).toBeChecked();
    expect(within(runsw).getByText("em uso")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Abrir o guia de primeiros passos" })).toBeInTheDocument();
  });
});

describe("Guia de boas-vindas — Neste computador", () => {
  it("passos com estado, foco no título, motor baixando, sugestões em grade e Baixar… abre o repositório", async () => {
    const { calls } = stub({ engines: [engine()] });
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(await screen.findByRole("button", { name: /Começar neste computador/ }));
    const heading = await screen.findByRole("heading", { name: "Baixar o motor de IA" });
    await waitFor(() => expect(heading).toHaveFocus());
    expect(screen.getByText("Neste computador · passo 1 de 3")).toBeInTheDocument();
    const steps = screen.getByRole("list", { name: "Passos" });
    expect(within(steps).getByRole("button", { name: /Passo 1: Motor de IA, A fazer/ })).toHaveAttribute("aria-current", "step");
    expect(await screen.findByText("40 MB")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Baixar o motor" }));
    expect(await screen.findByRole("dialog", { name: "Baixar o motor de IA" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancelar" }));

    await user.click(within(steps).getByRole("button", { name: /Passo 2: Um modelo/ }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Escolher um modelo" })).toHaveFocus());
    const sugs = screen.getByRole("list", { name: "Sugestões para este PC" });
    expect(within(sugs).getAllByRole("listitem")).toHaveLength(2); // a pesada demais fica de fora
    expect(sugs).toHaveTextContent("Sugestão principal");
    expect(sugs).toHaveTextContent("4,6 GB");
    expect(sugs).toHaveTextContent("cc-by-nc-4.0");
    expect(screen.getByText(/1 sugestão ficou de fora por ser pesada demais para este PC: Gigante 70B/)).toBeInTheDocument();
    const next = screen.getByRole("button", { name: /Próximo: carregar o modelo/ });
    expect(next).toBeDisabled();
    expect(next).toHaveAccessibleDescription("Escolha um modelo primeiro.");
    const buttons = within(sugs).getAllByRole("button", { name: "Baixar…" });
    expect(buttons[0]).toHaveClass("btn--primary");
    await user.click(buttons[1]!);
    expect(await screen.findByRole("dialog", { name: "bartowski/L3-8B-Stheno-v3.2-GGUF" })).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/hub/repos/bartowski/L3-8B-Stheno-v3.2-GGUF/files")).toBe(true);
  });

  it("o progresso do motor atualiza sem tirar o foco do botão", async () => {
    stub({
      engines: [
        engine({ state: "downloading", progress: 0.1, message: "Baixando o motor de IA… 4 / 40 MB" }),
        engine({ state: "downloading", progress: 0.3, message: "Baixando o motor de IA… 12 / 40 MB" }),
        engine({ state: "downloading", progress: 0.6, message: "Baixando o motor de IA… 24 / 40 MB" }),
        engine({ state: "downloading", progress: 0.9, message: "Baixando o motor de IA… 36 / 40 MB" }),
      ],
    });
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(await screen.findByRole("button", { name: /Começar neste computador/ }));
    const next = await screen.findByRole("button", { name: /Próximo: escolher um modelo/ });
    expect(next).toHaveAccessibleDescription("O download continua enquanto você escolhe o modelo.");
    act(() => next.focus());
    const bar = screen.getByRole("progressbar", { name: "Baixando o motor…" });
    await waitFor(() => expect(bar).toHaveAttribute("aria-valuenow", "90"), { timeout: 3000 });
    expect(next).toHaveFocus();
    expect(next).toBeInTheDocument();
    expect(screen.getByText("36 de 40 MB")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Passo 1: Motor de IA, Baixando… 90%/ })).toBeInTheDocument();
  });

  it("falha no download do motor: Ver o log e Tentar de novo", async () => {
    stub({ engines: [engine({ state: "error", message: "A conexão caiu aos 62%.", log: "linha do log" })] });
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(await screen.findByRole("button", { name: /Começar neste computador/ }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("O download do motor não terminou.");
    expect(alert).toHaveTextContent("Nada foi instalado.");
    await user.click(within(alert).getByRole("button", { name: "Ver o log" }));
    expect(await screen.findByRole("dialog", { name: "Log do motor de IA" })).toHaveTextContent("linha do log");
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toHaveClass("btn--primary");
  });

  it("radio do caminho com setas troca o caminho e mantém o foco no rádio", async () => {
    stub();
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(await screen.findByRole("button", { name: /Começar neste computador/ }));
    const local = await screen.findByRole("radio", { name: /Neste computador/ });
    act(() => local.focus());
    await user.keyboard("{ArrowDown}");
    const cli = screen.getByRole("radio", { name: /Por CLI/ });
    expect(cli).toBeChecked();
    expect(cli).toHaveFocus();
    expect(await screen.findByText("Por CLI · passo 1 de 3")).toBeInTheDocument();
  });

  it("Pular fecha o guia, grava e leva o foco à aba Modelos; Abrir o guia reabre onde parou", async () => {
    const { calls } = stub();
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(await screen.findByRole("button", { name: /Começar neste computador/ }));
    await user.click(screen.getByRole("button", { name: /Passo 2: Um modelo/ }));
    await user.click(screen.getByRole("button", { name: "Pular: já sei o que fazer" }));
    expect(await screen.findByRole("heading", { name: "Downloads" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("tab", { name: "Modelos" })).toHaveFocus());
    expect(screen.getByText(/Guia fechado. Para abrir de novo/)).toBeInTheDocument();
    expect(posted(calls, "/narrator/preferences")).toContainEqual({ welcome_guide: "pulado" });
    await user.click(screen.getByRole("button", { name: "Abrir o guia de primeiros passos" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Escolher um modelo" })).toHaveFocus());
    expect(posted(calls, "/narrator/preferences")).toContainEqual({ welcome_guide: "pendente" });
  });

  it("Buscar outros modelos fecha o guia e põe o foco na busca", async () => {
    stub();
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(await screen.findByRole("button", { name: /Começar neste computador/ }));
    await user.click(screen.getByRole("button", { name: /Passo 2: Um modelo/ }));
    await user.click(screen.getByRole("button", { name: /Buscar outros modelos/ }));
    await waitFor(() => expect(screen.getByRole("searchbox", { name: "Buscar modelos" })).toHaveFocus());
  });

  it("Já tenho modelos neste PC: Adicionar conclui o passo 2; o passo 3 escolhe por rádio e carrega com os padrões", async () => {
    const second = { ...MODEL, id: "n.gguf", name: "Outro-Q5_K_M.gguf", quant: "Q5_K_M" };
    let added = false;
    let started = false;
    const loading = engine({ installed: true, version: "b6290", state: "starting", active_model: "n.gguf" });
    const found = { path: "D:\IA\Mistral-Q4_K_M.gguf", folder: "D:\IA", name: "Mistral-Q4_K_M.gguf", quant: "Q4_K_M", size_bytes: 7 * GB, parts: 1, complete: true, fit: "gpu" };
    const { calls } = stub({
      extra: (path, init) => {
        if (path === "/models") return jsonResponse({ models: added ? [MODEL, second] : [], models_dir: "C:\m", active: null });
        if (path === "/models/scan") return jsonResponse({ found: [found], searched: ["D:\IA"], truncated: false });
        if (path === "/models/folders" && init.method === "POST") {
          added = true;
          return jsonResponse({ added: { path: "D:\IA", kind: "extra", exists: true }, folders: [] });
        }
        if (path === "/models/select") return jsonResponse({ active: "n.gguf", name: "Outro" });
        if (path === "/engine/start") {
          started = true;
          return jsonResponse(loading);
        }
        if (path === "/engine/status" && started) return jsonResponse(loading);
        return undefined;
      },
    });
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(await screen.findByRole("button", { name: /Começar neste computador/ }));
    await user.click(screen.getByRole("button", { name: /Passo 2: Um modelo/ }));
    await user.click(screen.getByRole("button", { name: "Já tenho modelos neste PC" }));
    const pc = await screen.findByRole("dialog", { name: "Carregar do computador" });
    await user.click(await within(pc).findByRole("button", { name: "Adicionar" }));
    await user.click(within(pc).getAllByRole("button", { name: "Fechar" }).at(-1)!);
    expect(await screen.findByText(/Você já tem um modelo:/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Passo 2: Um modelo, Mistral/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Próximo: carregar o modelo/ }));
    const pick = await screen.findByRole("group", { name: "Modelo para carregar" });
    const first = within(pick).getByRole("radio", { name: /Mistral/ });
    expect(first).toBeChecked();
    act(() => first.focus());
    await user.keyboard("{ArrowDown}");
    expect(within(pick).getByRole("radio", { name: /Outro/ })).toBeChecked();
    expect(within(pick).getByRole("radio", { name: /Outro/ })).toHaveFocus();
    expect(screen.getByText("4.096 tokens")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Carregar o modelo" }));
    await waitFor(() => expect(posted(calls, "/models/select")).toEqual([{ id: "n.gguf" }]));
    expect(await screen.findByText(/Carregando o modelo na memória/)).toBeInTheDocument();
  });
});

describe("Guia de boas-vindas — Por CLI", () => {
  it("ferramenta, sem login (Copiar o comando, Conferir de novo), teste e Usar com a confirmação", async () => {
    const copy = vi.fn(async () => undefined);
    const noLogin = { "cli-claude": cliStatus("cli-claude", { logged_in: false, ready: false, code: "cli_not_logged_in", account: null }), "cli-opencode": cliStatus("cli-opencode"), "cli-codex": cliStatus("cli-codex") };
    const ok = { "cli-claude": cliStatus("cli-claude"), "cli-opencode": cliStatus("cli-opencode"), "cli-codex": cliStatus("cli-codex") };
    const { calls } = stub({ clis: [noLogin, ok] });
    const user = userEvent.setup();
    render(<Harness copy={copy} />);
    await user.click(await screen.findByRole("button", { name: /Começar por CLI/ }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Escolher a ferramenta" })).toHaveFocus());
    const tools = screen.getByRole("group", { name: "CLI do Narrador" });
    expect(within(tools).getByRole("radio", { name: /Claude Code/ })).toBeChecked();
    expect(within(tools).getByRole("radio", { name: /Codex/ })).toBeEnabled();
    expect(tools).toHaveTextContent("Sem login");
    await user.click(screen.getByRole("button", { name: /Continuar com o Claude Code/ }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("O Claude Code está instalado, mas sem login.");
    expect(alert).toHaveTextContent("o Henduran nunca vê a sua senha nem o seu token");
    await user.click(within(alert).getByRole("button", { name: "Copiar o comando" }));
    expect(copy).toHaveBeenCalledWith("claude");
    await user.click(screen.getByRole("button", { name: "Conferir de novo" }));
    expect(await screen.findByText(/Claude Code 2.1.332 encontrado, com login/)).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/narrator/cli?refresh=true")).toBe(true);
    await user.click(screen.getByRole("button", { name: /Próximo: modelo e teste/ }));
    const field = await screen.findByRole("combobox", { name: "Modelo do Narrador" });
    await user.type(field, "haiku");
    const use = screen.getByRole("button", { name: "Usar o Claude Code" });
    expect(use).toHaveAccessibleDescription("Teste antes, se quiser.");
    await user.click(screen.getByRole("button", { name: "Testar conexão" }));
    expect(await screen.findByText("Respondeu em 6,1 s com haiku.")).toBeInTheDocument();
    expect(posted(calls, "/narrator/test")).toEqual([{ provider: "cli-claude", model: "haiku" }]);
    expect(screen.getByRole("button", { name: "Usar o Claude Code" })).toHaveClass("btn--primary");
    await user.click(screen.getByRole("button", { name: "Usar o Claude Code" }));
    const dialog = await screen.findByRole("dialog", { name: "Usar o Claude Code como Narrador?" });
    expect(dialog).toHaveTextContent("O texto da Jornada sai deste computador");
    expect(dialog).toHaveTextContent("Cada resposta gasta a cota da sua assinatura");
    await user.click(within(dialog).getByRole("checkbox", { name: "Entendi; não perguntar de novo" }));
    await user.click(within(dialog).getByRole("button", { name: "Usar o Claude Code" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "O Narrador tem voz" })).toHaveFocus());
    expect(posted(calls, "/narrator/preferences")).toContainEqual({ cli_privacy_ack: true });
    expect(posted(calls, "/narrator")).toEqual([{ provider: "cli-claude", model: "haiku", agent_model: null }]);
    expect(screen.getByRole("heading", { name: "O Narrador tem voz" }).closest("section")).toHaveTextContent("O Narrador agora usa o Claude Code (haiku)");
    await user.click(screen.getByRole("button", { name: /Ir para a tela Modelos/ }));
    // A tela normal abre na visão Por CLI, com o cabeçalho do CLI em uso.
    expect(await screen.findByRole("heading", { name: "Claude Code" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Onde o Narrador roda" })).toHaveTextContent("Narrador por CLI · fora deste PC");
    expect(screen.getByRole("region", { name: "Narrador" })).toHaveTextContent("haiku");
    expect(posted(calls, "/narrator/preferences")).toContainEqual({ welcome_guide: "concluido" });
  });

  it("não encontrado: passos, Copiar o endereço do site oficial e Procurar de novo", async () => {
    const copy = vi.fn(async () => undefined);
    stub({ clis: [{ "cli-claude": cliStatus("cli-claude"), "cli-opencode": cliStatus("cli-opencode", { installed: false, ready: false, version: null, logged_in: null, code: "cli_not_found", models: [] }), "cli-codex": cliStatus("cli-codex") }] });
    const user = userEvent.setup();
    render(<Harness copy={copy} />);
    await user.click(await screen.findByRole("button", { name: /Começar por CLI/ }));
    await user.click(screen.getByRole("radio", { name: /OpenCode/ }));
    await user.click(screen.getByRole("button", { name: /Continuar com o OpenCode/ }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("O OpenCode não foi encontrado neste computador.");
    expect(alert).toHaveTextContent("opencode");
    await user.click(within(alert).getByRole("button", { name: "Copiar o endereço do site" }));
    expect(copy).toHaveBeenCalledWith("https://opencode.ai");
    expect(screen.getByRole("button", { name: "Procurar de novo" })).toHaveClass("btn--primary");
    expect(screen.getByRole("button", { name: /Passo 2: Instalação e login, Não encontrado/ })).toBeInTheDocument();
  });

  it("Codex: escolhido na ferramenta, sem login mostra codex login; não encontrado copia o site oficial", async () => {
    const copy = vi.fn(async () => undefined);
    const base = { "cli-claude": cliStatus("cli-claude"), "cli-opencode": cliStatus("cli-opencode") };
    const noLogin = { ...base, "cli-codex": cliStatus("cli-codex", { logged_in: false, ready: false, code: "cli_not_logged_in", account: null }) };
    const missing = {
      ...base,
      "cli-codex": cliStatus("cli-codex", { installed: false, ready: false, version: null, logged_in: null, code: "cli_not_found", models: [] }),
    };
    stub({ clis: [noLogin, missing] });
    const user = userEvent.setup();
    render(<Harness copy={copy} />);
    await user.click(await screen.findByRole("button", { name: /Começar por CLI/ }));
    const tools = screen.getByRole("group", { name: "CLI do Narrador" });
    const codexRadio = within(tools).getByRole("radio", { name: /Codex/ });
    expect(codexRadio).toBeEnabled();
    expect(tools).toHaveTextContent("Da OpenAI. Usa a sua conta do ChatGPT.");
    expect(tools).not.toHaveTextContent("Em breve");
    await user.click(codexRadio);
    await user.click(screen.getByRole("button", { name: /Continuar com o Codex/ }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("O Codex está instalado, mas sem login.");
    await user.click(within(alert).getByRole("button", { name: "Copiar o comando" }));
    expect(copy).toHaveBeenCalledWith("codex login");
    await user.click(screen.getByRole("button", { name: "Conferir de novo" }));
    const box = await screen.findByRole("alert");
    await waitFor(() => expect(box).toHaveTextContent("O Codex não foi encontrado neste computador."));
    await user.click(within(screen.getByRole("alert")).getByRole("button", { name: "Copiar o endereço do site" }));
    expect(copy).toHaveBeenCalledWith("https://developers.openai.com/codex/cli");
  });

  it("primeira entrada: o cartão Por CLI cita os três CLIs", async () => {
    stub();
    render(<Harness />);
    const start = await screen.findByRole("button", { name: /Começar por CLI/ });
    const card = start.closest("article, section, div.mdl-gcard, li") ?? document.body;
    expect(card).toHaveTextContent("Usa o Claude Code, o OpenCode ou o Codex, com a assinatura que você já tem.");
    expect(card).toHaveTextContent("Codex: com login");
  });

  it("aberto pela Nova Jornada: o concluído oferece Voltar à Nova Jornada", async () => {
    const onBack = vi.fn();
    stub({ narratorState: narrator({ cli_privacy_ack: true }) });
    const user = userEvent.setup();
    render(<Harness onBack={onBack} />);
    await user.click(await screen.findByRole("button", { name: /Começar por CLI/ }));
    await user.click(screen.getByRole("button", { name: /Continuar com o Claude Code/ }));
    await user.click(await screen.findByRole("button", { name: /Próximo: modelo e teste/ }));
    await user.click(screen.getByRole("button", { name: "Usar o Claude Code" })); // aviso já aceito: sem confirmação
    await user.click(await screen.findByRole("button", { name: /Voltar à Nova Jornada/ }));
    expect(onBack).toHaveBeenCalledTimes(1);
  });
});

describe("Onde o Narrador roda — seletor e visão Por CLI", () => {
  it("seletor na linha das abas; Por CLI lista os CLIs; Usar pede confirmação na primeira vez; Voltar para o modelo local", async () => {
    const { calls } = stub({ models: [MODEL], clis: [{ "cli-claude": cliStatus("cli-claude"), "cli-opencode": cliStatus("cli-opencode", { logged_in: false, ready: false, code: "cli_not_logged_in" }), "cli-codex": cliStatus("cli-codex") }] });
    const user = userEvent.setup();
    render(<Harness />);
    const runsw = await screen.findByRole("radiogroup", { name: "Onde o Narrador roda" });
    await user.click(within(runsw).getByRole("radio", { name: /Por CLI/ }));
    const clis = await screen.findByRole("group", { name: "CLI" });
    await waitFor(() => expect(clis).toHaveTextContent("Pronto para usar"));
    expect(clis).toHaveTextContent("Sem login");
    expect(screen.getByText(/o texto da Jornada sai deste computador/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Usar o Claude Code" }));
    const dialog = await screen.findByRole("dialog", { name: "Usar o Claude Code como Narrador?" });
    await user.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(posted(calls, "/narrator")).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Usar o Claude Code" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usar o Claude Code" }));
    await waitFor(() => expect(screen.getByRole("region", { name: "CLI" })).toHaveTextContent("Claude Code pronto"));
    expect(screen.getByRole("region", { name: "Narrador" })).toHaveTextContent("agentes: o mesmo");
    expect(within(runsw).getByRole("radio", { name: /Por CLI/ })).toHaveAccessibleName(/em uso/);
    // OpenCode sem login: aviso e Usar desabilitado.
    await user.click(screen.getByRole("radio", { name: /OpenCode/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("O OpenCode está sem login.");
    expect(screen.getByRole("button", { name: "Usar o OpenCode" })).toBeDisabled();
    await user.click(screen.getByRole("radio", { name: /Claude Code/ }));
    await user.click(screen.getByRole("button", { name: "Voltar para o modelo local" }));
    await waitFor(() => expect(posted(calls, "/narrator")).toContainEqual({ provider: "local" }));
    expect(await screen.findByRole("heading", { name: "Downloads" })).toBeInTheDocument();
  });

  it("aviso aceito antes: Usar troca direto; Configurar no cabeçalho abre a visão Por CLI", async () => {
    const { calls } = stub({ models: [MODEL], narratorState: narrator({ cli_privacy_ack: true }) });
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(within(await screen.findByRole("radiogroup", { name: "Onde o Narrador roda" })).getByRole("radio", { name: /Por CLI/ }));
    await user.click(await screen.findByRole("button", { name: "Usar o Claude Code" }));
    await waitFor(() => expect(posted(calls, "/narrator")).toHaveLength(1));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.click(within(screen.getByRole("radiogroup", { name: "Onde o Narrador roda" })).getByRole("radio", { name: /Neste computador/ }));
    expect(await screen.findByRole("heading", { name: "Downloads" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Configurar" }));
    expect(await screen.findByRole("heading", { name: "Claude Code" })).toBeInTheDocument();
  });

  it("Por CLI: o Codex aparece habilitado, com a dica de modelo, Testar conexão e Usar", async () => {
    const { calls } = stub({ models: [MODEL], narratorState: narrator({ cli_privacy_ack: true }) });
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(within(await screen.findByRole("radiogroup", { name: "Onde o Narrador roda" })).getByRole("radio", { name: /Por CLI/ }));
    expect(screen.getByRole("radio", { name: /Por CLI/ }).closest("label")).toHaveAttribute("title", expect.stringContaining("Claude Code, OpenCode ou Codex"));
    const clis = await screen.findByRole("group", { name: "CLI" });
    expect(clis).not.toHaveTextContent("Em breve");
    const codexRow = within(clis).getByRole("radio", { name: /Codex/ });
    expect(codexRow).toBeEnabled();
    await user.click(codexRow);
    expect(await screen.findByRole("heading", { name: "Codex" })).toBeInTheDocument();
    expect(screen.getByText(/Um modelo da lista do Codex, como gpt-5.6-sol/)).toBeInTheDocument();
    expect(screen.getByText("Logado · conta ChatGPT")).toBeInTheDocument();
    await user.type(screen.getByRole("combobox", { name: "Modelo do Narrador" }), "gpt-5.6-luna");
    await user.click(screen.getByRole("button", { name: "Testar conexão" }));
    await waitFor(() => expect(posted(calls, "/narrator/test")).toEqual([{ provider: "cli-codex", model: "gpt-5.6-luna" }]));
    await user.click(screen.getByRole("button", { name: "Usar o Codex" }));
    await waitFor(() => expect(posted(calls, "/narrator")).toContainEqual(expect.objectContaining({ provider: "cli-codex", model: "gpt-5.6-luna" })));
  });

  it("ao abrir com um CLI em uso, mostra a visão Por CLI e o cabeçalho do CLI", async () => {
    stub({
      models: [MODEL],
      narratorState: narrator({ active: "cli-opencode", models: { "cli-claude": { model: null, agent_model: null }, "cli-opencode": { model: "openai/gpt-teste", agent_model: "opencode/big-pickle" }, "cli-codex": { model: null, agent_model: null } } }),
      engines: [engine({ installed: true, provider: "cli-opencode", provider_label: "OpenCode · openai/gpt-teste", provider_model: "openai/gpt-teste", provider_agent_model: "opencode/big-pickle" })],
    });
    render(<Harness />);
    expect(await screen.findByRole("heading", { name: "OpenCode" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Modelo do Narrador" })).toHaveValue("openai/gpt-teste");
    expect(screen.getByRole("region", { name: "Narrador" })).toHaveTextContent("agentes: opencode/big-pickle");
    expect(screen.getByRole("button", { name: "Voltar para o modelo local" })).toBeInTheDocument();
  });
});
