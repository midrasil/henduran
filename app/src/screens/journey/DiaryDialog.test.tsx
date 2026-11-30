import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DiaryNote, KnowledgeGroup, NpcBlock, NpcSheet } from "../../api/diary";
import { INFO } from "../../test/appHarness";
import { DiaryDialog } from "./DiaryDialog";

vi.setConfig({ testTimeout: 20000 });

afterEach(() => {
  vi.unstubAllGlobals();
});

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function npc(id: number, name: string, extra: Partial<NpcSheet> = {}): NpcSheet {
  return {
    id,
    name,
    role: "estalajadeiro",
    gender: "homem",
    age: "maduro",
    attitude: "neutra",
    home_place_id: "p1",
    home_place_name: "Estalagem do Corvo",
    in_scene: true,
    last_seen_scene_id: 2,
    last_seen_at: "2026-11-30T12:00:00Z",
    discovered: [],
    peeked: [],
    little_known: true,
    traits: ["calado", "leal"],
    appearance: "Avental manchado e bigode grisalho.",
    voice: "Fala baixo.",
    sample_line: "Aqui ninguém come de graça.",
    mannerisms: "Limpa o mesmo copo.",
    never_would: "Expulsar quem paga.",
    wants: "Manter a taverna aberta.",
    fears: "A guarda.",
    secret: "Vende o que ouve no balcão.",
    state: "",
    presence: { name, is_player: false, posture: "de pé", position: "atrás do balcão", holding: "um pano", mood: "", corrected: false },
    memories: [
      { id: 1, text: "A personagem pagou adiantado.", confidence: "viu", source: "extrator", scene_id: 7, scene_number: 2,
        message_id: 3, corrected: false, created_at: "t" },
    ],
    notes: [],
    ...extra,
  };
}

/** API do Diário em memória: anotações, "O que sei" e NPCs, com as rotas reais. */
function stubDiary() {
  const state = {
    notes: [] as DiaryNote[],
    knowledge: [
      { subject: "A carta", items: [
        { id: 1, text: "O selo é a garça.", origin: "viu", scene_id: 7, scene_number: 2, corrected: false, created_at: "t" },
        { id: 2, text: "Pode ser do irmão.", origin: "suspeita", scene_id: 7, scene_number: 2, corrected: false, created_at: "t" },
      ] },
      { subject: "O cais", items: [
        { id: 3, text: "Pagam em abrigo.", origin: "ouviu dizer", scene_id: 5, scene_number: 1, corrected: false, created_at: "t" },
      ] },
    ] as KnowledgeGroup[],
    npcs: [
      npc(1, "Osvaldo"),
      npc(2, "Maro", { in_scene: false, role: "barqueiro", presence: null, little_known: false, memories: [],
        discovered: [{ block: "motivacoes", scene_id: 5, scene_number: 1, created_at: "t" }] }),
    ],
    calls: [] as { method: string; path: string; body: unknown }[],
    nextId: 1,
    failNotes: false,
  };
  const now = () => new Date().toISOString();
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    const path = url.pathname;
    state.calls.push({ method, path: `${path}${url.search}`, body });
    const sheet = (id: number) => {
      const found = state.npcs.find((n) => n.id === id)!;
      return { ...found, notes: state.notes.filter((n) => n.npc_id === id) };
    };
    if (path === "/journeys/current/notes" && method === "GET") {
      return state.failNotes ? json({ detail: { code: "x", message: "O serviço caiu." } }, 500) : json({ notes: state.notes });
    }
    if (path === "/journeys/current/notes" && method === "POST") {
      const at = now();
      const note = { id: state.nextId++, text: body.text, npc_id: body.npc_id ?? null, created_at: at, updated_at: at };
      state.notes.push(note);
      return json({ note }, 201);
    }
    const noteMatch = /^\/journeys\/current\/notes\/(\d+)$/.exec(path);
    if (noteMatch) {
      const id = Number(noteMatch[1]);
      if (method === "DELETE") {
        state.notes = state.notes.filter((n) => n.id !== id);
        return json({ deleted: id });
      }
      const note = state.notes.find((n) => n.id === id)!;
      note.text = body.text;
      note.updated_at = now();
      return json({ note });
    }
    if (path === "/journeys/current/knowledge") return json({ subjects: state.knowledge });
    if (path === "/journeys/current/npcs") {
      const filter = url.searchParams.get("filter") ?? "todos";
      const list = state.npcs.filter((n) => filter === "todos" || (filter === "nesta_cena") === n.in_scene);
      return json({ filter, npcs: list });
    }
    const peekMatch = /^\/journeys\/current\/npcs\/(\d+)\/peek$/.exec(path);
    if (peekMatch) {
      const found = state.npcs.find((n) => n.id === Number(peekMatch[1]))!;
      const block = body.block as NpcBlock;
      found.peeked = body.peeked ? [...found.peeked, block] : found.peeked.filter((b) => b !== block);
      return json({ npc: sheet(found.id) });
    }
    const npcMatch = /^\/journeys\/current\/npcs\/(\d+)$/.exec(path);
    if (npcMatch) return json({ npc: sheet(Number(npcMatch[1])) });
    return json({ detail: { code: "nao_encontrado", message: path } }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  return state;
}

function setup() {
  const api = stubDiary();
  const user = userEvent.setup();
  const onClose = vi.fn();
  render(<DiaryDialog open onClose={onClose} info={INFO} characterName="Ilsa" />);
  return { api, user, onClose };
}

const openTab = async (user: ReturnType<typeof userEvent.setup>, name: string) => {
  await user.click(screen.getByRole("tab", { name }));
};

describe("Diário", () => {
  it("abre em Anotações, com as três abas verticais e o título com o nome da personagem", async () => {
    const { user } = setup();
    const dialog = screen.getByRole("dialog", { name: "Diário de Ilsa" });
    const tabs = within(dialog).getByRole("tablist", { name: "Seções do diário" });
    expect(tabs).toHaveAttribute("aria-orientation", "vertical");
    expect(within(tabs).getAllByRole("tab").map((t) => t.textContent)).toEqual(["Anotações", "O que sei", "NPCs que conheço"]);
    expect(within(tabs).getByRole("tab", { name: "Anotações" })).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByText("Nenhuma anotação ainda.")).toBeInTheDocument();
    // Teclado: seta para baixo vai à próxima aba e a carrega.
    within(tabs).getByRole("tab", { name: "Anotações" }).focus();
    await user.keyboard("{ArrowDown}");
    expect(within(tabs).getByRole("tab", { name: "O que sei" })).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByText("O selo é a garça.")).toBeInTheDocument();
  });

  it("anotações: cria, edita em linha e apaga, com data real", async () => {
    const { user, api } = setup();
    await screen.findByText("Nenhuma anotação ainda.");
    await user.type(screen.getByRole("textbox", { name: "Nova anotação" }), "Voltar ao cais.");
    await user.click(screen.getByRole("button", { name: "Salvar anotação" }));
    expect(await screen.findByText("Voltar ao cais.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Nova anotação" })).toHaveValue("");
    expect(screen.getByText(/^Hoje, \d\d:\d\d$/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Editar" }));
    const edit = screen.getByRole("textbox", { name: "Editar anotação" });
    await user.clear(edit);
    await user.type(edit, "Voltar ao cais à noite.");
    await user.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByText("Voltar ao cais à noite.")).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "PATCH" && c.path === "/journeys/current/notes/1")).toBe(true);
    await user.click(screen.getByRole("button", { name: "Apagar" }));
    expect(await screen.findByText("Nenhuma anotação ainda.")).toBeInTheDocument();
    expect(api.notes).toEqual([]);
  });

  it("erro ao carregar aparece com Tentar de novo, sem travar", async () => {
    const { user, api } = setup();
    api.failNotes = true;
    await openTab(user, "O que sei");
    await openTab(user, "Anotações");
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar as anotações: O serviço caiu.");
    api.failNotes = false;
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Nenhuma anotação ainda.")).toBeInTheDocument();
  });

  it("O que sei: agrupado por assunto, com a origem em texto e a Cena", async () => {
    const { user } = setup();
    await openTab(user, "O que sei");
    const carta = await screen.findByRole("region", { name: "A carta" });
    const facts = within(carta).getAllByRole("listitem");
    expect(facts[0]).toHaveTextContent("O selo é a garça.");
    expect(facts[0]).toHaveTextContent("viu pessoalmente");
    expect(facts[0]).toHaveTextContent("Cena 2");
    expect(facts[1]).toHaveTextContent("suspeita");
    expect(within(screen.getByRole("region", { name: "O cais" })).getByText("ouviu dizer")).toBeInTheDocument();
  });

  it("NPCs: filtros, lista e ficha com etiquetas; Stats sem valores", async () => {
    const { user, api } = setup();
    await openTab(user, "NPCs que conheço");
    const list = await screen.findByRole("list", { name: "NPCs" });
    expect(within(list).getAllByRole("button").map((b) => b.querySelector("b")?.textContent)).toEqual(["Osvaldo", "Maro"]);
    expect(await screen.findByRole("heading", { name: "Osvaldo" })).toBeInTheDocument();
    expect(screen.getByText("Pouco conhecido")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Estado atual" })).toHaveTextContent("atrás do balcão");
    expect(screen.getByRole("region", { name: "O que sabe e lembra" })).toHaveTextContent("A personagem pagou adiantado.");
    expect(screen.getByRole("region", { name: "Relações" })).toHaveTextContent("Neutra");
    const group = screen.getByRole("group", { name: "Filtrar NPCs" });
    await user.click(within(group).getByRole("button", { name: "Fora da Cena" }));
    expect(within(group).getByRole("button", { name: "Fora da Cena" })).toHaveAttribute("aria-pressed", "true");
    expect(await screen.findByRole("heading", { name: "Maro" })).toBeInTheDocument();
    expect(api.calls.some((c) => c.path === "/journeys/current/npcs?filter=fora_da_cena")).toBe(true);
    expect(screen.getAllByText("Fora da Cena").length).toBeGreaterThan(1);
    // Bloco descoberto: aparece normal, com a Cena.
    const motives = screen.getByRole("region", { name: "Motivações" });
    expect(motives).toHaveTextContent("Manter a taverna aberta.");
    expect(motives).toHaveTextContent("Descoberto na Cena 1.");
    await user.click(screen.getByRole("tab", { name: "Stats" }));
    expect(screen.getByText("Ainda não definido: a ficha de regras do NPC vem da fatia 3 do Astra.")).toBeInTheDocument();
  });

  it("bloco escondido: Tem certeza? (foco em Cancelar, Esc e fundo fecham só o popup); revelar e esconder de novo", async () => {
    const { user, api } = setup();
    await openTab(user, "NPCs que conheço");
    await screen.findByRole("heading", { name: "Osvaldo" });
    const secret = screen.getByRole("region", { name: "Segredo" });
    expect(secret).toHaveTextContent("Você ainda não sabe.");
    expect(secret).not.toHaveTextContent("Vende o que ouve");
    // Esc fecha só o popup.
    await user.click(within(secret).getByRole("button", { name: "Revelar o segredo (spoiler)" }));
    let ask = screen.getByRole("alertdialog", { name: "Tem certeza?" });
    expect(within(ask).getByRole("button", { name: "Cancelar" })).toHaveFocus();
    expect(ask).toHaveTextContent("Revelar o segredo de Osvaldo é spoiler");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Diário de Ilsa" })).toBeInTheDocument();
    // O fundo também fecha só o popup.
    await user.click(within(secret).getByRole("button", { name: "Revelar o segredo (spoiler)" }));
    const backdrops = document.querySelectorAll(".dialog-backdrop");
    await user.click(backdrops[backdrops.length - 1] as HTMLElement);
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Diário de Ilsa" })).toBeInTheDocument();
    expect(api.calls.some((c) => c.path.endsWith("/peek"))).toBe(false);
    // Revelar mesmo assim: espiado, com a nota de spoiler e o olho riscado.
    await user.click(within(secret).getByRole("button", { name: "Revelar o segredo (spoiler)" }));
    ask = screen.getByRole("alertdialog", { name: "Tem certeza?" });
    await user.click(within(ask).getByRole("button", { name: "Revelar mesmo assim" }));
    const opened = await screen.findByText("Vende o que ouve no balcão.");
    const region = screen.getByRole("region", { name: "Segredo" });
    expect(region).toContainElement(opened);
    expect(region).toHaveTextContent("Spoiler: Ilsa ainda não descobriu isto na história.");
    expect(api.calls.find((c) => c.path === "/journeys/current/npcs/1/peek")?.body).toEqual({ block: "segredo", peeked: true });
    // Esconder de novo: sem confirmação.
    await user.click(within(region).getByRole("button", { name: "Esconder o segredo de novo" }));
    await waitFor(() => expect(screen.getByRole("region", { name: "Segredo" })).toHaveTextContent("Você ainda não sabe."));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(api.calls.filter((c) => c.path.endsWith("/peek")).at(-1)?.body).toEqual({ block: "segredo", peeked: false });
  });

  it("anotação sobre o NPC aparece na ficha", async () => {
    const { user, api } = setup();
    await openTab(user, "NPCs que conheço");
    await screen.findByRole("heading", { name: "Osvaldo" });
    await user.type(screen.getByRole("textbox", { name: "Nova anotação sobre Osvaldo" }), "Sabe mais do que diz.");
    await user.click(screen.getByRole("button", { name: "Salvar" }));
    const mine = screen.getByRole("region", { name: "Suas anotações sobre este personagem" });
    expect(await within(mine).findByText("Sabe mais do que diz.")).toBeInTheDocument();
    expect(api.calls.find((c) => c.method === "POST" && c.path === "/journeys/current/notes")?.body).toEqual({
      text: "Sabe mais do que diz.",
      npc_id: 1,
    });
  });
});
