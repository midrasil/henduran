import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DiaryNote, KnowledgeGroup, NpcBlock, NpcSheet } from "../../api/diary";
import { INFO } from "../../test/appHarness";
import { DiaryDialog, type DiaryTarget } from "./DiaryDialog";

vi.setConfig({ testTimeout: 20000 });

afterEach(() => {
  vi.unstubAllGlobals();
});

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

/** O nome real da jovem pastora: o serviço NUNCA o envia antes da descoberta (só aparece aqui no teste). */
const HIDDEN_NAME = "Nessa";
const SINCE = "2026-11-30T12:00:00Z";
const AFTER = "2026-11-30T13:00:00Z";
const BEFORE = "2026-11-29T10:00:00Z";

function npc(id: number, extra: Partial<NpcSheet>): NpcSheet {
  return {
    id,
    name: null,
    alias: "desconhecido",
    article: "o",
    descriptor: null,
    name_found: null,
    name_new: false,
    role: "",
    gender: "homem",
    age: "adulto",
    attitude: "neutra",
    home_place_id: null,
    home_place_name: null,
    in_scene: false,
    last_seen_scene_id: null,
    last_seen_scene_number: null,
    last_seen_at: null,
    origin_scene_id: null,
    origin_scene_number: null,
    knowledge_count: 0,
    new: false,
    discovered: [],
    peeked: [],
    little_known: true,
    traits: [],
    appearance: "",
    voice: "",
    sample_line: "",
    mannerisms: "",
    never_would: "",
    wants: "",
    fears: "",
    secret: "",
    state: "",
    presence: null,
    memories: [],
    knowledge: [],
    notes: [],
    ...extra,
  };
}

const PASTORA = { id: 2, name: null, alias: "jovem pastora", article: "a" as const };
const OSVALDO = { id: 1, name: "Osvaldo Breu", alias: "taberneiro", article: "o" as const };

function data() {
  const knowledge: KnowledgeGroup[] = [
    {
      subject: "A carta",
      items: [
        { id: 1, text: "O selo é a garça de três penas.", origin: "viu", scene_id: 30, scene_number: 3, corrected: false, created_at: AFTER, people: [], new: true },
        { id: 2, text: "O taberneiro deixou o caldo passar sem cobrar.", origin: "viu", scene_id: 30, scene_number: 3, corrected: false, created_at: BEFORE, people: [OSVALDO], new: false },
      ],
    },
    {
      subject: "Gente de Norilunde",
      items: [
        { id: 3, text: "Uma moça de cajado entrou correndo pelos portões.", origin: "viu", scene_id: 10, scene_number: 1, corrected: false, created_at: BEFORE, people: [PASTORA], new: false },
        { id: 4, text: "Está fugindo de alguém.", origin: "suspeita", scene_id: 10, scene_number: 1, corrected: false, created_at: BEFORE, people: [PASTORA], new: false },
        { id: 5, text: "Os barqueiros pagam em teto e sopa.", origin: "ouviu dizer", scene_id: 20, scene_number: 2, corrected: false, created_at: BEFORE, people: [], new: false },
      ],
    },
  ];
  const npcs: NpcSheet[] = [
    npc(1, {
      ...OSVALDO,
      descriptor: "um taberneiro corpulento de avental manchado",
      name_found: { scene_id: 30, scene_number: 3, message_id: 7, source: "extrator", how: "alguém disse", created_at: AFTER },
      name_new: true,
      role: "Taberneiro do Corvo Manco",
      in_scene: true,
      origin_scene_id: 30,
      origin_scene_number: 3,
      last_seen_scene_id: 30,
      last_seen_scene_number: 3,
      knowledge_count: 2,
      discovered: [{ block: "personalidade", scene_id: 30, scene_number: 3, created_at: AFTER }],
      little_known: false,
      traits: ["rabugento"],
      voice: "Fala baixo e arrastado.",
      mannerisms: "Limpa o mesmo copo.",
      appearance: "Avental manchado, bigode grisalho.",
      home_place_name: "Corvo Manco",
      wants: "Manter a taverna aberta.",
      secret: "Vende o que ouve no balcão.",
      presence: { name: "Osvaldo Breu", is_player: false, posture: "de pé", position: "atrás do balcão", holding: "um pano", mood: "resmungão", corrected: false },
      knowledge: [],
    }),
    npc(3, {
      alias: "homem de capa cinzenta",
      in_scene: true,
      origin_scene_id: 20,
      origin_scene_number: 2,
      last_seen_scene_number: 3,
      descriptor: "um homem de capa cinzenta",
    }),
    npc(4, { alias: "homem de capa cinzenta", in_scene: true, origin_scene_id: 30, origin_scene_number: 3, last_seen_scene_number: 3 }),
    npc(2, {
      ...PASTORA,
      descriptor: "uma jovem pastora com medo, escapando de algo",
      role: "Pastora",
      gender: "mulher",
      attitude: "desconfiada",
      origin_scene_id: 10,
      origin_scene_number: 1,
      last_seen_scene_id: 10,
      last_seen_scene_number: 1,
      knowledge_count: 2,
      appearance: "Moça magra, de cajado e capuz de lã crua.",
      wants: "Chegar a Peraria.",
      secret: "Viu homens enterrando alguém perto do vau.",
      memories: [{ id: 9, text: "A personagem a viu passar correndo.", confidence: "viu", source: "extrator", scene_id: 10, scene_number: 1, message_id: 2, corrected: false, created_at: BEFORE }],
    }),
  ];
  npcs[3]!.knowledge = knowledge[1]!.items.slice(0, 2);
  npcs[0]!.knowledge = [knowledge[0]!.items[1]!];
  return { knowledge, npcs };
}

/** API do Diário em memória, com as rotas reais. */
function stubDiary(opts: { empty?: boolean } = {}) {
  const base = data();
  const state = {
    notes: [] as DiaryNote[],
    knowledge: opts.empty ? [] : base.knowledge,
    npcs: opts.empty ? [] : base.npcs,
    calls: [] as { method: string; path: string; body: unknown }[],
    nextId: 1,
    failKnowledge: false,
  };
  const now = () => new Date().toISOString();
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    const path = url.pathname;
    state.calls.push({ method, path: `${path}${url.search}`, body });
    const sheet = (id: number) => ({ ...state.npcs.find((n) => n.id === id)!, notes: state.notes.filter((n) => n.npc_id === id) });
    if (path === "/journeys/current/diary/open") return json({ opened_at: now(), since: SINCE });
    if (path === "/journeys/current/notes" && method === "GET") return json({ notes: state.notes });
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
      note.updated_at = new Date(Date.now() + 60000).toISOString();
      return json({ note });
    }
    if (path === "/journeys/current/knowledge") {
      return state.failKnowledge ? json({ detail: { code: "x", message: "O serviço caiu." } }, 500) : json({ subjects: state.knowledge });
    }
    if (path === "/journeys/current/npcs") return json({ filter: "todos", npcs: state.npcs });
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

const TITLES = new Map([
  [10, "Os portões de Norilunde"],
  [20, "Costas para o cais"],
  [30, "A carta da garça"],
]);

function setup(opts: { empty?: boolean; target?: DiaryTarget | null } = {}) {
  const api = stubDiary(opts);
  const user = userEvent.setup();
  const onClose = vi.fn();
  const props = { onClose, info: INFO, characterName: "Ilsa", inScene: true, sceneTitles: TITLES, target: opts.target ?? null };
  const view = render(<DiaryDialog open {...props} />);
  const reopen = (target: DiaryTarget | null = null) => {
    view.rerender(<DiaryDialog {...props} open={false} />);
    view.rerender(<DiaryDialog {...props} open target={target} />);
  };
  return { api, user, onClose, reopen };
}

const dialog = () => screen.getByRole("dialog", { name: "Diário de Ilsa" });
const tab = (name: RegExp) => within(dialog()).getByRole("tab", { name });
const live = () => screen.getByTestId("diario-live");
const openConhecidos = async (user: ReturnType<typeof userEvent.setup>) => {
  await user.click(tab(/^Conhecidos/));
  return screen.findByRole("group", { name: "Filtrar NPCs" });
};

describe("Diário: janela, abas e teclado", () => {
  it("abre em O que sei, com as três abas e a contagem; registra a abertura antes de ler", async () => {
    const { api } = setup();
    const tabs = within(dialog()).getByRole("tablist", { name: "Seções do diário" });
    expect(within(tabs).getAllByRole("tab").map((t) => t.querySelector(".dj-tab__l")?.textContent)).toEqual(["O que sei", "Conhecidos", "Anotações"]);
    expect(tab(/^O que sei/)).toHaveAttribute("aria-selected", "true");
    expect(await within(dialog()).findByRole("tab", { name: "O que sei, 5" })).toHaveFocus();
    expect(within(dialog()).getByRole("tab", { name: "Conhecidos, 4" })).toHaveAttribute("tabindex", "-1");
    const order = api.calls.map((c) => c.path);
    expect(order.indexOf("/journeys/current/diary/open")).toBeLessThan(order.indexOf("/journeys/current/knowledge"));
    expect(within(dialog()).getByRole("button", { name: "Fechar o diário" })).toBeInTheDocument();
  });

  it("setas nos dois sentidos, Home e End; só a aba ativa na tabulação; lembra a última aba ao reabrir", async () => {
    const { user, reopen } = setup();
    await screen.findByText("O selo é a garça de três penas.");
    tab(/^O que sei/).focus();
    await user.keyboard("{ArrowDown}");
    expect(tab(/^Conhecidos/)).toHaveFocus();
    expect(tab(/^Conhecidos/)).toHaveAttribute("tabindex", "0");
    expect(tab(/^O que sei/)).toHaveAttribute("tabindex", "-1");
    await user.keyboard("{ArrowRight}");
    expect(tab(/^Anotações/)).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{ArrowLeft}");
    expect(tab(/^Conhecidos/)).toHaveFocus();
    await user.keyboard("{ArrowUp}");
    expect(tab(/^O que sei/)).toHaveFocus();
    await user.keyboard("{End}");
    expect(tab(/^Anotações/)).toHaveFocus();
    await user.keyboard("{Home}");
    expect(tab(/^O que sei/)).toHaveFocus();
    await user.click(tab(/^Anotações/));
    act(() => reopen());
    expect(tab(/^Anotações/)).toHaveAttribute("aria-selected", "true");
  });

  it("erro ao carregar aparece com Tentar de novo, sem travar", async () => {
    const api = stubDiary();
    api.failKnowledge = true;
    const user = userEvent.setup();
    render(<DiaryDialog open onClose={vi.fn()} info={INFO} characterName="Ilsa" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar o que você sabe: O serviço caiu.");
    api.failKnowledge = false;
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("O selo é a garça de três penas.")).toBeInTheDocument();
  });

  it("vazios: O que sei, Conhecidos e Anotações", async () => {
    const { user } = setup({ empty: true });
    expect(await screen.findByText("Ilsa ainda não descobriu nada.")).toBeInTheDocument();
    await user.click(tab(/^Conhecidos/));
    expect(await screen.findByText("Ilsa ainda não conhece ninguém.")).toBeInTheDocument();
    await user.click(tab(/^Anotações/));
    expect(await screen.findByText("Nenhuma anotação ainda.")).toBeInTheDocument();
  });
});

describe("Diário: O que sei", () => {
  it("origem por ícone e texto, Cena com título, marca novo, agrupar e filtrar com contagem", async () => {
    const { user } = setup();
    const carta = await screen.findByRole("region", { name: "A carta" });
    const first = within(carta).getAllByRole("listitem")[0]!;
    expect(first).toHaveTextContent("viu");
    expect(first).toHaveTextContent("Cena 3, A carta da garça");
    expect(first.querySelector(".dj-new")).toHaveTextContent("novo");
    expect(first.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByText("5 registros")).toBeInTheDocument();

    const origin = screen.getByRole("group", { name: "Origem" });
    await user.click(within(origin).getByRole("button", { name: "Suspeita" }));
    expect(within(origin).getByRole("button", { name: "Suspeita" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("1 de 5 registros")).toBeInTheDocument();
    expect(live()).toHaveTextContent("1 registro");
    expect(screen.getByText("Está fugindo de alguém.").closest("li")).toHaveClass("kn-suspeita");

    await user.click(within(screen.getByRole("group", { name: "Agrupar por" })).getByRole("button", { name: "Pessoa" }));
    const pessoa = screen.getByRole("region", { name: "jovem pastora, nome desconhecido" });
    expect(within(pessoa).getByText("Está fugindo de alguém.")).toBeInTheDocument();

    await user.click(within(origin).getByRole("button", { name: "Todas" }));
    await user.click(within(screen.getByRole("group", { name: "Agrupar por" })).getByRole("button", { name: "Cena" }));
    expect(screen.getByRole("region", { name: "Cena 1, Os portões de Norilunde" })).toBeInTheDocument();
  });

  it("chip da pessoa (nome desconhecido) abre a ficha em Conhecidos, com o foco no nome", async () => {
    const { user } = setup();
    await screen.findByText("Uma moça de cajado entrou correndo pelos portões.");
    const chips = screen.getAllByRole("button", { name: "Ver a ficha de jovem pastora, nome desconhecido" });
    await user.click(chips[0]!);
    const heading = await screen.findByRole("heading", { name: "jovem pastora, nome desconhecido" });
    await waitFor(() => expect(heading).toHaveFocus());
    expect(tab(/^Conhecidos/)).toHaveAttribute("aria-selected", "true");
  });
});

describe("Diário: Conhecidos e ficha", () => {
  it("lista agrupada com contagens, filtros com aria-pressed e identificador repetido com a Cena", async () => {
    const { user } = setup();
    const filters = await openConhecidos(user);
    expect(within(filters).getByRole("button", { name: "Todos 4" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("list", { name: "Nesta Cena" })).toBeInTheDocument();
    const fora = screen.getByRole("list", { name: "Fora da Cena" });
    const pastora = within(fora).getByRole("button", { name: /jovem pastora, nome desconhecido/ });
    expect(pastora).toHaveTextContent("Fora da Cena · vista na Cena 1");
    expect(pastora).toHaveTextContent("Ilsa sabe 2 coisas");
    expect(screen.getByRole("button", { name: /homem de capa cinzenta · Cena 2, nome desconhecido/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /homem de capa cinzenta · Cena 3, nome desconhecido/ })).toBeInTheDocument();
    const osvaldo = screen.getByRole("button", { name: /^Osvaldo Breu/ });
    expect(osvaldo).toHaveTextContent("nome novo");
    expect(osvaldo).toHaveTextContent("1 de 3 páginas");

    await user.click(within(filters).getByRole("button", { name: "Fora da Cena 1" }));
    expect(within(filters).getByRole("button", { name: "Fora da Cena 1" })).toHaveAttribute("aria-pressed", "true");
    expect(live()).toHaveTextContent("1 NPC");
    expect(screen.queryByRole("button", { name: /^Osvaldo Breu/ })).not.toBeInTheDocument();
  });

  it("lista → ficha → lista: foco no nome, Voltar à lista devolve o foco ao item e preserva o filtro; setas andam entre os itens", async () => {
    const { user } = setup();
    const filters = await openConhecidos(user);
    const osvaldo = screen.getByRole("button", { name: /^Osvaldo Breu/ });
    osvaldo.focus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("button", { name: /homem de capa cinzenta · Cena 2/ })).toHaveFocus();
    await user.keyboard("{End}");
    expect(screen.getByRole("button", { name: /jovem pastora/ })).toHaveFocus();

    await user.click(within(filters).getByRole("button", { name: "Fora da Cena 1" }));
    await user.click(screen.getByRole("button", { name: /jovem pastora/ }));
    const heading = await screen.findByRole("heading", { name: "jovem pastora, nome desconhecido" });
    await waitFor(() => expect(heading).toHaveFocus());
    expect(screen.queryByRole("group", { name: "Filtrar NPCs" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Voltar à lista" }));
    await waitFor(() => expect(screen.getByRole("button", { name: /jovem pastora/ })).toHaveFocus());
    expect(within(screen.getByRole("group", { name: "Filtrar NPCs" })).getByRole("button", { name: "Fora da Cena 1" })).toHaveAttribute("aria-pressed", "true");
  });

  it("ficha com nome desconhecido: só o identificador, sem vazar o nome; páginas em branco e a ficha de regras", async () => {
    const { user } = setup();
    await openConhecidos(user);
    await user.click(screen.getByRole("button", { name: /jovem pastora/ }));
    const ficha = await screen.findByRole("article", { name: "jovem pastora, nome desconhecido" });
    expect(within(ficha).getByText("nome ainda não conhecido")).toBeInTheDocument();
    expect(ficha).toHaveTextContent("Pastora · vista pela primeira vez na Cena 1, Os portões de Norilunde");
    expect(ficha).toHaveTextContent("Pouco conhecida");
    expect(ficha).toHaveTextContent("Uma jovem pastora com medo, escapando de algo.");
    expect(within(ficha).getByRole("region", { name: "O que Ilsa sabe da jovem pastora" })).toHaveTextContent("Uma moça de cajado");
    expect(within(ficha).getByRole("region", { name: "O que sabe e lembra" })).toHaveTextContent("A personagem a viu passar correndo.");
    const gaps = within(ficha).getByRole("region", { name: "Páginas em branco" });
    expect(within(gaps).getByRole("listitem", { name: "Personalidade e voz" })).toHaveTextContent("Aparece quando a Cena mostrar como fala e se comporta.");
    expect(within(gaps).getByRole("listitem", { name: "Segredo" })).toHaveTextContent("Se houver um, aparece quando a história o revelar.");
    expect(gaps).not.toHaveTextContent("enterrando");
    expect(within(gaps).queryByText(/^Nome$/)).not.toBeInTheDocument();
    expect(ficha).toHaveTextContent("Ficha de regras: ainda não definida (vem da fatia 3 do Astra).");
    // O nome não descoberto nunca aparece, nem em atributos.
    expect(document.body.innerHTML).not.toContain(HIDDEN_NAME);
  });

  it("ficha com nome conhecido: nome, Antes do nome, bloco descoberto com a Cena e a marca novo, Agora pelo Estado da Cena", async () => {
    const { user } = setup();
    await openConhecidos(user);
    await user.click(screen.getByRole("button", { name: /^Osvaldo Breu/ }));
    const ficha = await screen.findByRole("article", { name: "Osvaldo Breu" });
    expect(ficha).toHaveTextContent("nome novo · Cena 3");
    expect(ficha).not.toHaveTextContent("nome ainda não conhecido");
    const linhas = within(ficha).getByRole("region", { name: "Em poucas linhas" });
    expect(linhas).toHaveTextContent("Antes do nometaberneiro");
    expect(linhas).toHaveTextContent("De pé, atrás do balcão; resmungão; segura um pano.");
    const pers = within(ficha).getByRole("region", { name: "Personalidade e voz" });
    expect(pers).toHaveTextContent("descoberto na Cena 3");
    expect(pers).toHaveTextContent("novo");
    expect(pers).toHaveTextContent("Fala baixo e arrastado.");
    expect(within(ficha).getByRole("listitem", { name: "Motivações" })).not.toHaveTextContent("Manter a taverna aberta.");
  });

  it("espiar: Tem certeza? com Cancelar em foco; Esc fecha só o popup; revelar marca spoiler; o olho riscado esconde sem confirmar", async () => {
    const { user, api, onClose } = setup();
    await openConhecidos(user);
    await user.click(screen.getByRole("button", { name: /jovem pastora/ }));
    const ficha = await screen.findByRole("article", { name: "jovem pastora, nome desconhecido" });
    const eye = () => within(ficha).getByRole("button", { name: /segredo/ });
    expect(eye()).toHaveAccessibleName("Espiar o segredo (spoiler): jovem pastora (nome desconhecido)");
    await user.click(eye());
    let ask = screen.getByRole("alertdialog", { name: "Tem certeza?" });
    expect(within(ask).getByRole("button", { name: "Cancelar" })).toHaveFocus();
    expect(ask).toHaveTextContent("Espiar o segredo da jovem pastora é spoiler");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    expect(api.calls.some((c) => c.path.endsWith("/peek"))).toBe(false);

    await user.click(eye());
    ask = screen.getByRole("alertdialog", { name: "Tem certeza?" });
    await user.click(within(ask).getByRole("button", { name: "Revelar mesmo assim" }));
    const tile = await within(ficha).findByText("Viu homens enterrando alguém perto do vau.");
    expect(tile.closest("li")).toHaveTextContent("Espiado: spoiler. Ilsa não sabe disto, e nada muda na história.");
    expect(api.calls.find((c) => c.path === "/journeys/current/npcs/2/peek")?.body).toEqual({ block: "segredo", peeked: true });
    await waitFor(() => expect(live()).toHaveTextContent("O segredo aparece agora, marcado como spoiler."));

    await user.click(within(ficha).getByRole("button", { name: /Esconder o segredo de novo/ }));
    await waitFor(() => expect(within(ficha).queryByText("Viu homens enterrando alguém perto do vau.")).not.toBeInTheDocument());
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(api.calls.filter((c) => c.path.endsWith("/peek")).at(-1)?.body).toEqual({ block: "segredo", peeked: false });
  });

  it("abre direto na ficha (rótulo de fala, ver no diário) com o foco no nome", async () => {
    setup({ target: { npcId: 1 } });
    const heading = await screen.findByRole("heading", { name: "Osvaldo Breu" });
    await waitFor(() => expect(heading).toHaveFocus());
    expect(tab(/^Conhecidos/)).toHaveAttribute("aria-selected", "true");
  });
});

describe("Diário: busca", () => {
  it("destaca o termo e agrupa; sem resultado explica o alcance; nunca acha o nome não descoberto nem o que não foi descoberto", async () => {
    const { user } = setup();
    await screen.findByText("O selo é a garça de três penas.");
    const search = screen.getByRole("searchbox", { name: "Buscar no diário" });
    await user.type(search, "garca");
    const results = screen.getByRole("region", { name: "Resultados da busca" });
    expect(within(results).getByRole("heading", { name: /Busca: “garca”/ })).toBeInTheDocument();
    expect(within(results).getByRole("region", { name: "O que sei (1)" })).toBeInTheDocument();
    expect(results.querySelector("mark")?.textContent).toBe("garça");
    expect(tab(/^O que sei/)).toHaveAttribute("aria-selected", "true");

    await user.clear(search);
    await user.type(search, HIDDEN_NAME);
    expect(await within(screen.getByRole("region", { name: "Resultados da busca" })).findByText("Nada encontrado.")).toBeInTheDocument();
    expect(screen.getByText(/Nomes que ela ainda não descobriu não entram\./)).toBeInTheDocument();

    // Um bloco não descoberto (o segredo da pastora) também não entra, mesmo com as fichas lidas.
    await user.clear(search);
    await user.type(search, "enterrando");
    await waitFor(() => expect(screen.getByText("Nada encontrado.")).toBeInTheDocument());
    // O que está descoberto, sim (a voz de Osvaldo, da ficha).
    await user.clear(search);
    await user.type(search, "arrastado");
    expect(await within(screen.getByRole("region", { name: "Resultados da busca" })).findByRole("region", { name: "NPCs (1)" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Limpar a busca" }));
    expect(search).toHaveValue("");
    expect(screen.getByRole("tabpanel", { name: /^O que sei/ })).toBeInTheDocument();
  });

  it("resultado → ficha → Voltar aos resultados devolve a busca e o foco; Esc no campo limpa sem fechar", async () => {
    const { user, onClose } = setup();
    await screen.findByText("O selo é a garça de três penas.");
    const search = screen.getByRole("searchbox", { name: "Buscar no diário" });
    await user.type(search, "pastora");
    const results = screen.getByRole("region", { name: "Resultados da busca" });
    const row = within(within(results).getByRole("region", { name: "NPCs (1)" })).getByRole("button", { name: /jovem pastora/ });
    await user.click(row);
    await screen.findByRole("heading", { name: "jovem pastora, nome desconhecido" });
    await user.click(screen.getByRole("button", { name: "Voltar aos resultados de “pastora”" }));
    expect(search).toHaveValue("pastora");
    await waitFor(() => expect(screen.getByRole("button", { name: /jovem pastora, nome desconhecido/ })).toHaveFocus());

    search.focus();
    await user.keyboard("{Escape}");
    expect(search).toHaveValue("");
    expect(onClose).not.toHaveBeenCalled();
  });
});

describe("Diário: Esc em camadas", () => {
  it("ficha → lista → fecha", async () => {
    const { user, onClose } = setup();
    await openConhecidos(user);
    await user.click(screen.getByRole("button", { name: /^Osvaldo Breu/ }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Osvaldo Breu" })).toHaveFocus());
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.getByRole("button", { name: /^Osvaldo Breu/ })).toHaveFocus());
    expect(onClose).not.toHaveBeenCalled();
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});

describe("Diário: anotações", () => {
  it("cria com Sobre (o identificador, nunca o nome), edita e apaga com confirmação na própria anotação; Esc cancela a edição", async () => {
    const { user, api, onClose } = setup();
    await user.click(tab(/^Anotações/));
    expect(await screen.findByText("Nenhuma anotação ainda.")).toBeInTheDocument();
    const sobre = screen.getByRole("combobox", { name: "Sobre" });
    expect(within(sobre).getByRole("option", { name: "jovem pastora (nome desconhecido)" })).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "Nova anotação" }), "Seguir a pastora.");
    await user.selectOptions(sobre, "2");
    await user.click(screen.getByRole("button", { name: "Salvar anotação" }));
    expect(await screen.findByText("Seguir a pastora.")).toBeInTheDocument();
    expect(api.calls.find((c) => c.method === "POST" && c.path === "/journeys/current/notes")?.body).toEqual({ text: "Seguir a pastora.", npc_id: 2 });
    expect(live()).toHaveTextContent("Anotação salva");
    expect(screen.getByRole("button", { name: "Ver a ficha de jovem pastora, nome desconhecido" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Editar a anotação de/ }));
    const edit = screen.getByRole("textbox", { name: "Editar a anotação" });
    await waitFor(() => expect(edit).toHaveFocus());
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("textbox", { name: "Editar a anotação" })).not.toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /^Editar a anotação de/ }));
    await user.clear(screen.getByRole("textbox", { name: "Editar a anotação" }));
    await user.type(screen.getByRole("textbox", { name: "Editar a anotação" }), "Seguir a pastora até o vau.");
    await user.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByText("Seguir a pastora até o vau.")).toBeInTheDocument();
    expect(screen.getByText(/editada/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Apagar a anotação de/ }));
    expect(screen.getByRole("alert")).toHaveTextContent("Apagar esta anotação?");
    await waitFor(() => expect(screen.getByRole("button", { name: "Cancelar" })).toHaveFocus());
    await user.keyboard("{Escape}");
    expect(screen.queryByText("Apagar esta anotação?")).not.toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: /^Apagar a anotação de/ }));
    await user.click(screen.getByRole("button", { name: "Apagar" }));
    expect(await screen.findByText("Nenhuma anotação ainda.")).toBeInTheDocument();
    expect(api.notes).toEqual([]);
  });

  it("anotação sobre o NPC na própria ficha", async () => {
    const { user, api } = setup();
    await openConhecidos(user);
    await user.click(screen.getByRole("button", { name: /jovem pastora/ }));
    await screen.findByRole("article", { name: "jovem pastora, nome desconhecido" });
    const field = screen.getByRole("textbox", { name: "Nova anotação sobre jovem pastora (nome desconhecido)" });
    expect(field).toHaveAttribute("placeholder", "Anotar sobre a jovem pastora…");
    await user.type(field, "Sabe mais do que diz.");
    await user.click(screen.getByRole("button", { name: "Anotar" }));
    const mine = screen.getByRole("region", { name: "Suas anotações" });
    expect(await within(mine).findByText("Sabe mais do que diz.")).toBeInTheDocument();
    expect(api.calls.find((c) => c.method === "POST" && c.path === "/journeys/current/notes")?.body).toEqual({ text: "Sabe mais do que diz.", npc_id: 2 });
  });
});
