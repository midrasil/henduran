import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { FolderPicker } from "../api/folderPicker";
import type { SkillCandidate, SkillDetail, SkillPreview, SkillSummary } from "../api/skills";
import { useEngineStatus } from "../hooks/useEngineStatus";
import { jsonResponse } from "../test/fakeFetch";
import { ModelsView } from "./ModelsView";

const info = { port: 5000, token: "t" };
const GB = 2 ** 30;
const SHA = "a".repeat(64);
const COMMIT = "c".repeat(40);

function skill(patch: Partial<SkillSummary>): SkillSummary {
  return {
    id: "sistema/x",
    source: "sistema",
    folder: "x",
    name: "x",
    description: "",
    license: "MIT",
    license_source: "skill",
    adult: false,
    enabled: false,
    tags: [],
    origin: { kind: "caliope", repo: "CODED-Xavier/Caliope", commit: COMMIT },
    size: 100,
    readable: true,
    ...patch,
  };
}

const BASE: SkillSummary[] = [
  skill({ id: "importada/taverns", source: "importada", folder: "taverns", name: "taverns", description: "Nomes de estalagens medievais.", origin: { kind: "github", owner: "dono", repo: "rpg", commit: COMMIT } }),
  skill({ id: "sistema/noir", folder: "noir", name: "Estilo noir", description: "Tom seco, chuva e becos.", enabled: true }),
  skill({ id: "sistema/romance", folder: "romance", name: "Romance lento", description: "Laços afetivos.", license: null, license_source: null, adult: true }),
  skill({ id: "sistema/viagem", folder: "viagem", name: "Acontecimentos de viagem", description: "Encontros na estrada." }),
];

function listResponse(skills: SkillSummary[]) {
  return {
    skills,
    counts: {
      total: skills.length,
      active: skills.filter((s) => s.enabled).length,
      system: skills.filter((s) => s.source === "sistema").length,
      imported: skills.filter((s) => s.source === "importada").length,
      adult: skills.filter((s) => s.adult).length,
    },
    max_active: 3,
  };
}

const ENGINE = { state: "stopped", message: "", progress: 0, installed: true, version: "b1", variant: "vulkan", verified: true, active_model: null, active_model_name: null, log: "", provider: "local" };

type Route = (path: string, init: RequestInit, body: unknown) => Response | undefined | Promise<Response | undefined>;

function stub(state: { skills: SkillSummary[] }, route: Route = () => undefined) {
  const calls: { path: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const path = url.replace("http://127.0.0.1:5000", "");
      const body = init.body ? JSON.parse(init.body as string) : undefined;
      calls.push({ path, method: init.method ?? "GET", body });
      const custom = await route(path, init, body);
      if (custom) return custom;
      if (path === "/skills") return jsonResponse(listResponse(state.skills));
      const toggle = /^\/skills\/(sistema|importada)\/([^/]+)\/enabled$/.exec(path);
      if (toggle && init.method === "POST") {
        const id = `${toggle[1]}/${decodeURIComponent(toggle[2] ?? "")}`;
        state.skills = state.skills.map((s) => (s.id === id ? { ...s, enabled: (body as { enabled: boolean }).enabled } : s));
        const active = state.skills.filter((s) => s.enabled).length;
        return jsonResponse({ id, enabled: (body as { enabled: boolean }).enabled, active, max_active: 3, over_limit: active > 3 });
      }
      if (path === "/engine/status") return jsonResponse(ENGINE);
      if (path === "/hardware") return jsonResponse({ gpus: [], ram_bytes: 16 * GB, cpu: "", os: "Windows" });
      if (path === "/models") return jsonResponse({ models: [], models_dir: "C:\\m", active: null });
      if (path === "/models/suggestions") return jsonResponse({ suggestions: [], search_terms: [] });
      if (path === "/hub/downloads") return jsonResponse({ downloads: [] });
      if (path === "/models/folders") return jsonResponse({ folders: [{ path: "C:\\m", kind: "app", exists: true }] });
      throw new Error(`rota inesperada: ${path}`);
    }),
  );
  return calls;
}

function Harness({ pickFolder }: { pickFolder?: FolderPicker }) {
  const engine = useEngineStatus(info, 10);
  return (
    <ModelsView
      info={info}
      engine={engine.status}
      engineError={engine.error}
      onEngineChange={engine.setStatus}
      refreshEngine={engine.refresh}
      copyText={async () => undefined}
      pickFolder={pickFolder ?? (async () => undefined)}
    />
  );
}

async function openSkills(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("tab", { name: /Skills/ }));
  return screen.findByRole("heading", { name: /^Skills \(/ });
}

const card = (name: string) => screen.getAllByRole("listitem").find((li) => li.querySelector(".list-card__title")?.textContent === name)!;
const chip = (label: RegExp) => screen.getByRole("button", { name: label });

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Aba Skills — lista e filtros", () => {
  it("selo com as ativas, cartões com origem, licença, +18 e Remover só nas importadas", async () => {
    stub({ skills: [...BASE] });
    const user = userEvent.setup();
    render(<Harness />);
    const tab = await screen.findByRole("tab", { name: /Skills/ });
    await waitFor(() => expect(tab).toHaveTextContent(/^Skills\s*1\b/));
    expect(within(tab).getByText("(1 ativa)")).toHaveClass("visually-hidden");
    await openSkills(user);
    const imported = card("taverns");
    expect(imported).toHaveTextContent("Importada · GitHub");
    expect(within(imported).getByRole("button", { name: "Remover" })).toBeInTheDocument();
    const noir = card("Estilo noir");
    expect(noir).toHaveTextContent("Do sistema · Caliope");
    expect(noir).toHaveTextContent("Ativa");
    expect(within(noir).getByRole("button", { name: "Desativar" })).toBeInTheDocument();
    expect(within(noir).queryByRole("button", { name: "Remover" })).not.toBeInTheDocument();
    const romance = card("Romance lento");
    expect(romance).toHaveTextContent("+18");
    expect(romance).toHaveTextContent("Sem licença informada");
  });

  it("filtros com contadores, busca por assunto e +18 sem padrão marcado", async () => {
    stub({ skills: [...BASE] });
    const user = userEvent.setup();
    render(<Harness />);
    await openSkills(user);
    expect(chip(/^Todas 4$/)).toHaveAttribute("aria-pressed", "true");
    expect(chip(/^Ativas 1$/)).toBeInTheDocument();
    expect(chip(/^Do sistema 3$/)).toBeInTheDocument();
    expect(chip(/^Importadas 1$/)).toBeInTheDocument();
    const adult = screen.getByRole("checkbox", { name: "Ocultar conteúdo adulto (+18)" });
    expect(adult).not.toBeChecked();

    await user.click(chip(/^Ativas/));
    expect(screen.getByRole("heading", { name: "Skills (1)" })).toBeInTheDocument();
    expect(card("Estilo noir")).toBeTruthy();
    await user.click(chip(/^Todas/));

    await user.click(adult);
    expect(chip(/^Todas 3$/)).toBeInTheDocument();
    expect(chip(/^Do sistema 2$/)).toBeInTheDocument();
    expect(screen.queryByText("Romance lento")).not.toBeInTheDocument();
    await user.click(adult);

    await user.type(screen.getByRole("searchbox", { name: "Buscar skill" }), "chuva becos");
    expect(screen.getByRole("heading", { name: "Skills (1)" })).toBeInTheDocument();
    expect(card("Estilo noir")).toBeTruthy();
  });

  it("ativar envia o pedido e o aviso aparece ao passar de 3 ativas", async () => {
    const state = {
      skills: BASE.map((s, i) => ({ ...s, enabled: i > 0 && i < 3 })).concat(skill({ id: "sistema/outra", folder: "outra", name: "Outra", enabled: true })),
    };
    const calls = stub(state);
    const user = userEvent.setup();
    render(<Harness />);
    await openSkills(user);
    expect(screen.queryByText(/Cada Cena usa até 3 ao mesmo tempo/)).not.toBeInTheDocument();
    await user.click(within(card("Acontecimentos de viagem")).getByRole("button", { name: "Ativar" }));
    expect(calls.find((c) => c.path === "/skills/sistema/viagem/enabled")?.body).toEqual({ enabled: true });
    expect(await screen.findByText(/Você tem 4 skills ativas\. Cada Cena usa até 3 ao mesmo tempo/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("tab", { name: /Skills/ })).toHaveTextContent(/^Skills\s*4\b/));
    await user.click(within(card("Outra")).getByRole("button", { name: "Desativar" }));
    await waitFor(() => expect(screen.queryByText(/Você tem 4 skills ativas/)).not.toBeInTheDocument());
  });

  it("Ver detalhes mostra licença, SKILL.md e os scripts ignorados", async () => {
    const detail: SkillDetail = {
      ...BASE[1]!,
      skill_md: "---\nname: noir\n---\n# Estilo noir",
      files: [
        { path: "SKILL.md", size: 30, status: "texto", reason: null },
        { path: "scripts/gerar.py", size: 12, status: "ignorado", reason: "ignorado: nunca é executado" },
      ],
      files_truncated: false,
      version: "1.0",
      author: null,
      homepage: null,
      removable: false,
    };
    stub({ skills: [...BASE] }, (path) => (path === "/skills/sistema/noir" ? jsonResponse(detail) : undefined));
    const user = userEvent.setup();
    render(<Harness />);
    await openSkills(user);
    await user.click(within(card("Estilo noir")).getByRole("button", { name: "Ver detalhes" }));
    const dialog = await screen.findByRole("dialog", { name: "Estilo noir" });
    expect(await within(dialog).findByText("# Estilo noir", { exact: false })).toBeInTheDocument();
    expect(within(dialog).getByText("ignorado: nunca é executado")).toBeInTheDocument();
    expect(dialog).toHaveTextContent("Licença: MIT · versão 1.0");
    expect(dialog).toHaveTextContent("As skills do sistema não podem ser removidas");
    expect(within(dialog).queryByRole("button", { name: "Remover" })).not.toBeInTheDocument();
  });
});

const CANDIDATE: SkillCandidate = {
  path: "skills/taverns",
  folder: "taverns",
  name: "taverns",
  description: "Nomes de estalagens.",
  license: null,
  license_source: null,
  adult: false,
  skill_md: "---\nname: taverns\n---\n# Nomes de tavernas",
  skill_md_sha256: SHA,
  files: [
    { path: "SKILL.md", size: 40, status: "texto", reason: null },
    { path: "scripts/gerar.py", size: 12, status: "ignorado", reason: "ignorado: nunca é executado" },
  ],
  text_bytes: 40,
  exists: false,
};

describe("Aba Skills — importação", () => {
  it("do skills.sh: lê o comando colado, mostra o conteúdo, exige a confirmação e entra desativada", async () => {
    const preview: SkillPreview = {
      source: { kind: "github", owner: "dono", repo: "rpg", ref: "main", path: "", skills: ["taverns"], commit: COMMIT, url: "https://github.com/dono/rpg", license: null },
      skills: [CANDIDATE],
      more: 0,
      truncated: false,
      missing: [],
      warning: "Muitas skills do skills.sh foram feitas para programar e podem não servir para narração.",
    };
    const state = { skills: BASE.slice(1) };
    const calls = stub(state, (path, init, body) => {
      if (path === "/skills/import/github/preview") return jsonResponse(preview);
      if (path === "/skills/import/github" && init.method === "POST") {
        const added = skill({ id: "importada/taverns", source: "importada", folder: "taverns", name: "taverns", origin: { kind: "github" } });
        state.skills = [added, ...state.skills];
        return jsonResponse({ ...added, skill_md: "", files: [], files_truncated: false, version: null, author: null, homepage: null, removable: true, body }, 201);
      }
      return undefined;
    });
    const user = userEvent.setup();
    render(<Harness />);
    await openSkills(user);
    await user.click(screen.getByRole("button", { name: /Adicionar skill/ }));
    await user.click(screen.getByRole("menuitem", { name: "Importar do skills.sh ou do GitHub…" }));
    const dialog = await screen.findByRole("dialog", { name: "Importar do skills.sh ou do GitHub" });
    await user.type(within(dialog).getByRole("textbox", { name: "Comando, link ou dono/repositório" }), "npx skills add https://github.com/dono/rpg --skill taverns");
    await user.click(within(dialog).getByRole("button", { name: "Procurar skills no repositório" }));
    expect(calls.find((c) => c.path === "/skills/import/github/preview")?.body).toEqual({ text: "npx skills add https://github.com/dono/rpg --skill taverns" });

    const review = await screen.findByRole("dialog", { name: "Conferir antes de importar" });
    expect(review).toHaveTextContent("sem licença informada");
    expect(review).toHaveTextContent("podem não servir para narração");
    expect(review).toHaveTextContent("# Nomes de tavernas");
    expect(within(review).getByText("ignorado: nunca é executado")).toBeInTheDocument();
    expect(review).toHaveTextContent("A skill entra desativada");
    const importBtn = within(review).getByRole("button", { name: "Importar" });
    expect(importBtn).toBeDisabled();
    await user.click(within(review).getByRole("checkbox", { name: "Li o conteúdo e confio nesta fonte" }));
    await user.click(importBtn);
    expect(calls.find((c) => c.path === "/skills/import/github")?.body).toEqual({
      owner: "dono", repo: "rpg", commit: COMMIT, path: "skills/taverns", skill_md_sha256: SHA, trusted: true,
    });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(chip(/^Importadas 1$/)).toHaveAttribute("aria-pressed", "true");
    expect(within(card("taverns")).getByRole("button", { name: "Ativar" })).toBeInTheDocument();
  });

  it("de uma pasta: o seletor do Windows devolve o caminho e a prévia começa sozinha", async () => {
    const preview: SkillPreview = { source: { kind: "pasta", path: "D:\\Skills\\feira" }, skills: [{ ...CANDIDATE, path: "" }], more: 0, truncated: false, missing: [], warning: null };
    const calls = stub({ skills: [...BASE] }, (path) => (path === "/skills/import/folder/preview" ? jsonResponse(preview) : undefined));
    const picker = vi.fn(async () => "D:\\Skills\\feira");
    const user = userEvent.setup();
    render(<Harness pickFolder={picker} />);
    await openSkills(user);
    await user.click(screen.getByRole("button", { name: /Adicionar skill/ }));
    await user.click(screen.getByRole("menuitem", { name: "Importar de uma pasta…" }));
    expect(picker).toHaveBeenCalled();
    const review = await screen.findByRole("dialog", { name: "Conferir antes de importar" });
    expect(calls.find((c) => c.path === "/skills/import/folder/preview")?.body).toEqual({ path: "D:\\Skills\\feira" });
    expect(review).toHaveTextContent("pasta D:\\Skills\\feira");
  });

  it("de uma pasta fora do Tauri: pede o caminho colado", async () => {
    stub({ skills: [...BASE] });
    const user = userEvent.setup();
    render(<Harness />);
    await openSkills(user);
    await user.click(screen.getByRole("button", { name: /Adicionar skill/ }));
    await user.click(screen.getByRole("menuitem", { name: "Importar de uma pasta…" }));
    const dialog = await screen.findByRole("dialog", { name: "Importar de uma pasta" });
    expect(within(dialog).getByRole("textbox", { name: "Caminho completo da pasta" })).toBeInTheDocument();
  });
});

describe("Procurar neste PC — seletor de pasta", () => {
  it("Adicionar pasta… usa o seletor do Windows quando existe", async () => {
    const calls = stub({ skills: [] }, (path, init) =>
      path === "/models/folders" && init.method === "POST"
        ? jsonResponse({ added: { path: "D:\\Modelos", kind: "extra", exists: true }, folders: [{ path: "C:\\m", kind: "app", exists: true }, { path: "D:\\Modelos", kind: "extra", exists: true }] })
        : undefined,
    );
    const picker = vi.fn(async () => "D:\\Modelos");
    const user = userEvent.setup();
    render(<Harness pickFolder={picker} />);
    await user.click(await screen.findByRole("tab", { name: "Procurar neste PC" }));
    await user.click(await screen.findByRole("button", { name: /Adicionar pasta/ }));
    await waitFor(() => expect(calls.find((c) => c.path === "/models/folders" && c.method === "POST")?.body).toEqual({ path: "D:\\Modelos" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("cancelar o seletor não faz nada", async () => {
    const calls = stub({ skills: [] });
    const user = userEvent.setup();
    render(<Harness pickFolder={async () => null} />);
    await user.click(await screen.findByRole("tab", { name: "Procurar neste PC" }));
    await user.click(await screen.findByRole("button", { name: /Adicionar pasta/ }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(calls.some((c) => c.path === "/models/folders" && c.method === "POST")).toBe(false);
  });
});
