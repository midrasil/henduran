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
      if (path === "/models/scan") return jsonResponse({ found: [], searched: [], truncated: false });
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
  return screen.findByRole("heading", { name: "Skills ativas e importadas" });
}

/** Cartão do lado direito (ativas e importadas). */
const card = (name: string) =>
  within(screen.getByRole("list", { name: "Skills ativas e importadas" }))
    .getAllByRole("listitem")
    .find((li) => li.querySelector(".list-card__title")?.textContent === name)!;
/** Linha do acervo (lado esquerdo). */
const libraryList = () => screen.getByRole("list", { name: "Skills do acervo" });
const libraryNames = () => within(libraryList()).getAllByRole("button").map((b) => b.querySelector("b")?.textContent);

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Aba Skills — acervo à esquerda, ativas e importadas à direita", () => {
  it("selo com as ativas; à esquerda só o acervo inativo, com marcas +18 e !; à direita ativas e importadas", async () => {
    stub({ skills: [...BASE] });
    const user = userEvent.setup();
    render(<Harness />);
    const tab = await screen.findByRole("tab", { name: /Skills/ });
    await waitFor(() => expect(tab).toHaveTextContent(/^Skills\s*1\b/));
    expect(within(tab).getByText("(1 ativa)")).toHaveClass("visually-hidden");
    await openSkills(user);

    expect(libraryNames()).toEqual(["Romance lento", "Acontecimentos de viagem"]);
    const romance = within(libraryList()).getByRole("button", { name: /Romance lento/ });
    expect(romance).toHaveTextContent("+18");
    expect(romance).toHaveTextContent("Sem licença informada");
    expect(within(screen.getByRole("complementary", { name: "Acervo de skills" })).queryByRole("heading")).not.toBeInTheDocument();

    expect(screen.getByText("1 de 3 ativas · até 3 por Cena · scripts nunca são executados")).toBeInTheDocument();
    const imported = card("taverns");
    expect(imported).toHaveTextContent("Importada · GitHub");
    expect(within(imported).getByRole("button", { name: "Ativar" })).toBeInTheDocument();
    expect(within(imported).getByRole("button", { name: "Remover" })).toBeInTheDocument();
    const noir = card("Estilo noir");
    expect(noir).toHaveTextContent("Do sistema · Caliope");
    expect(noir).toHaveTextContent("Ativa");
    expect(within(noir).getByRole("button", { name: "Desativar" })).toBeInTheDocument();
    expect(within(noir).getByRole("button", { name: "Ver detalhes" })).toBeInTheDocument();
    expect(within(noir).queryByRole("button", { name: "Remover" })).not.toBeInTheDocument();
    // Os filtros antigos (Todas, Ativas, Do sistema, Importadas) saíram.
    expect(screen.queryByRole("button", { name: /^Todas/ })).not.toBeInTheDocument();
  });

  it("busca por assunto e menu de filtros (+18 e sem licença, sem padrão marcado) com Limpar filtros", async () => {
    stub({ skills: [...BASE, skill({ id: "sistema/feira", folder: "feira", name: "Feira medieval", description: "Barracas e pregões." })] });
    const user = userEvent.setup();
    render(<Harness />);
    await openSkills(user);
    await user.type(screen.getByRole("searchbox", { name: "Buscar skills" }), "estrada");
    expect(libraryNames()).toEqual(["Acontecimentos de viagem"]);
    await user.click(screen.getByRole("button", { name: "Limpar a busca" }));
    expect(libraryNames()).toHaveLength(3);

    await user.click(screen.getByRole("button", { name: "Filtros" }));
    const menu = screen.getByRole("menu", { name: "Filtros" });
    const adult = within(menu).getByRole("menuitemcheckbox", { name: "Ocultar conteúdo adulto (+18)" });
    const noLicense = within(menu).getByRole("menuitemcheckbox", { name: "Esconder as sem licença informada" });
    expect(adult).toHaveAttribute("aria-checked", "false");
    expect(noLicense).toHaveAttribute("aria-checked", "false");
    await user.click(adult);
    expect(adult).toHaveAttribute("aria-checked", "true");
    expect(libraryNames()).not.toContain("Romance lento");
    await user.click(noLicense);
    expect(screen.getByRole("button", { name: "Filtros (2 filtros ativos)" })).toBeInTheDocument();
    // Limpar filtros fecha o menu e devolve o foco ao funil.
    await user.click(within(menu).getByRole("menuitem", { name: "Limpar filtros" }));
    expect(libraryNames()).toContain("Romance lento");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Filtros" })).toHaveFocus();
  });

  it("clicar numa skill do acervo abre os detalhes; Ativar a leva para o cartão da direita", async () => {
    const detail: SkillDetail = {
      ...BASE[3]!,
      skill_md: "---\nname: viagem\n---\n# Acontecimentos de viagem",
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
    const calls = stub({ skills: [...BASE] }, (path) => (path === "/skills/sistema/viagem" ? jsonResponse(detail) : undefined));
    const user = userEvent.setup();
    render(<Harness />);
    await openSkills(user);
    await user.click(within(libraryList()).getByRole("button", { name: /Acontecimentos de viagem/ }));
    const dialog = await screen.findByRole("dialog", { name: "Acontecimentos de viagem" });
    expect(await within(dialog).findByText("# Acontecimentos de viagem", { exact: false })).toBeInTheDocument();
    expect(within(dialog).getByText("ignorado: nunca é executado")).toBeInTheDocument();
    expect(dialog).toHaveTextContent("Licença: MIT · versão 1.0");
    expect(dialog).toHaveTextContent("Do sistema · Caliope");
    expect(dialog).toHaveTextContent("As skills do sistema não podem ser removidas");
    expect(within(dialog).queryByRole("button", { name: "Remover" })).not.toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Ativar" }));
    expect(calls.find((c) => c.path === "/skills/sistema/viagem/enabled")?.body).toEqual({ enabled: true });
    await waitFor(() => expect(within(dialog).getByRole("button", { name: "Desativar" })).toBeInTheDocument());
    await user.click(within(dialog).getByRole("button", { name: "Fechar" }));
    expect(libraryNames()).not.toContain("Acontecimentos de viagem");
    expect(within(card("Acontecimentos de viagem")).getByRole("button", { name: "Desativar" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Skills ativas e importadas" })).toHaveFocus();
  });

  it("o aviso aparece ao passar de 3 ativas (por Cena) e desativar devolve a skill ao acervo", async () => {
    const state = {
      skills: BASE.map((s, i) => ({ ...s, enabled: i > 0 && i < 3 })).concat(skill({ id: "sistema/outra", folder: "outra", name: "Outra", enabled: true })),
    };
    const calls = stub(state);
    const user = userEvent.setup();
    render(<Harness />);
    await openSkills(user);
    expect(screen.queryByText(/Cada Cena usa até 3 ao mesmo tempo/)).not.toBeInTheDocument();
    await user.click(within(card("taverns")).getByRole("button", { name: "Ativar" }));
    expect(calls.find((c) => c.path === "/skills/importada/taverns/enabled")?.body).toEqual({ enabled: true });
    expect(await screen.findByText(/Você tem 4 skills ativas\. Cada Cena usa até 3 ao mesmo tempo/)).toBeInTheDocument();
    expect(screen.getByText("4 de 3 ativas · até 3 por Cena · scripts nunca são executados")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("tab", { name: /Skills/ })).toHaveTextContent(/^Skills\s*4\b/));
    await user.click(within(card("Outra")).getByRole("button", { name: "Desativar" }));
    await waitFor(() => expect(screen.queryByText(/Você tem 4 skills ativas/)).not.toBeInTheDocument());
    expect(libraryNames()).toContain("Outra");
  });

  it("muitas skills no acervo: Mostrar mais", async () => {
    const many = Array.from({ length: 65 }, (_, i) => skill({ id: `sistema/s${i}`, folder: `s${i}`, name: `Skill ${String(i).padStart(2, "0")}` }));
    stub({ skills: many });
    const user = userEvent.setup();
    render(<Harness />);
    await openSkills(user);
    expect(libraryNames()).toHaveLength(60);
    expect(screen.getByText(/mostrando 60 de 65/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Mostrar mais 5" }));
    expect(libraryNames()).toHaveLength(65);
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
  it("botão + só com ícone; do skills.sh: lê o comando colado, exige a confirmação e a skill entra desativada à direita", async () => {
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
    const add = screen.getByRole("button", { name: "Adicionar skill" });
    expect(add).toHaveAttribute("title", "Adicionar skill");
    expect(add).toHaveAttribute("aria-haspopup", "menu");
    await user.click(add);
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
    await waitFor(() => expect(within(card("taverns")).getByRole("button", { name: "Ativar" })).toBeInTheDocument());
    expect(libraryNames()).not.toContain("taverns");
  });

  it("de uma pasta: o seletor do Windows devolve o caminho e a prévia começa sozinha", async () => {
    const preview: SkillPreview = { source: { kind: "pasta", path: "D:\\Skills\\feira" }, skills: [{ ...CANDIDATE, path: "" }], more: 0, truncated: false, missing: [], warning: null };
    const calls = stub({ skills: [...BASE] }, (path) => (path === "/skills/import/folder/preview" ? jsonResponse(preview) : undefined));
    const picker = vi.fn(async () => "D:\\Skills\\feira");
    const user = userEvent.setup();
    render(<Harness pickFolder={picker} />);
    await openSkills(user);
    await user.click(screen.getByRole("button", { name: "Adicionar skill" }));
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
    await user.click(screen.getByRole("button", { name: "Adicionar skill" }));
    await user.click(screen.getByRole("menuitem", { name: "Importar de uma pasta…" }));
    const dialog = await screen.findByRole("dialog", { name: "Importar de uma pasta" });
    expect(within(dialog).getByRole("textbox", { name: "Caminho completo da pasta" })).toBeInTheDocument();
  });
});

/** Sem modelos, a aba abre o guia (seção 14): Neste computador, passo 2, Já tenho modelos neste PC. */
async function openPcFromGuide(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: /Começar neste computador/ }));
  await user.click(screen.getByRole("button", { name: /Passo 2: Um modelo/ }));
  await user.click(screen.getByRole("button", { name: "Já tenho modelos neste PC" }));
}

describe("Carregar do computador — seletor de pasta", () => {
  it("Adicionar pasta… usa o seletor do Windows quando existe", async () => {
    const calls = stub({ skills: [] }, (path, init) =>
      path === "/models/folders" && init.method === "POST"
        ? jsonResponse({ added: { path: "D:\\Modelos", kind: "extra", exists: true }, folders: [{ path: "C:\\m", kind: "app", exists: true }, { path: "D:\\Modelos", kind: "extra", exists: true }] })
        : undefined,
    );
    const picker = vi.fn(async () => "D:\\Modelos");
    const user = userEvent.setup();
    render(<Harness pickFolder={picker} />);
    await openPcFromGuide(user);
    const pc = await screen.findByRole("dialog", { name: "Carregar do computador" });
    await user.click(within(pc).getByRole("button", { name: /Adicionar pasta/ }));
    await waitFor(() => expect(calls.find((c) => c.path === "/models/folders" && c.method === "POST")?.body).toEqual({ path: "D:\\Modelos" }));
    expect(screen.queryByRole("dialog", { name: "Adicionar pasta de modelos" })).not.toBeInTheDocument();
  });

  it("cancelar o seletor não faz nada", async () => {
    const calls = stub({ skills: [] });
    const user = userEvent.setup();
    render(<Harness pickFolder={async () => null} />);
    await openPcFromGuide(user);
    const pc = await screen.findByRole("dialog", { name: "Carregar do computador" });
    await user.click(within(pc).getByRole("button", { name: /Adicionar pasta/ }));
    expect(screen.queryByRole("dialog", { name: "Adicionar pasta de modelos" })).not.toBeInTheDocument();
    expect(calls.some((c) => c.path === "/models/folders" && c.method === "POST")).toBe(false);
  });
});
