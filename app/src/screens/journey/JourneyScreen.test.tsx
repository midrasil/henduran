import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EngineStatus } from "../../api/engine";
import { ENGINE_IDLE, INFO, stubGame } from "../../test/appHarness";
import { snapshotOf, summary, type FakeGameOptions } from "../../test/fakeGameApi";
import { controlledSse, sse, sseResponse } from "../../test/fakeFetch";
import { OPENING_TEXT, sceneOf } from "../../test/fakeJourneyScreen";
import { RULES } from "../../test/gameData";
import { JourneyScreen, type PortraitRetry } from "./JourneyScreen";

vi.setConfig({ testTimeout: 20000 });

afterEach(() => {
  vi.unstubAllGlobals();
});

const READY = { ...ENGINE_IDLE, provider: "fake" } as EngineStatus;
const NO_MODEL = { ...ENGINE_IDLE, provider: "local", installed: false } as EngineStatus;

function setup(
  options: FakeGameOptions = {},
  engine: EngineStatus = READY,
  prepare?: (api: ReturnType<typeof stubGame>["api"]) => void,
  portraitRetry: PortraitRetry | null = null,
) {
  const game = stubGame({ journeys: [summary()], ...options });
  const snapshot = snapshotOf(summary());
  game.api.state.open = snapshot;
  prepare?.(game.api);
  const onOpenModels = vi.fn();
  const copyText = vi.fn(async () => undefined);
  const user = userEvent.setup();
  render(
    <JourneyScreen
      info={INFO}
      snapshot={snapshot}
      rules={RULES}
      engine={engine}
      onOpenModels={onOpenModels}
      onBackToMenu={vi.fn()}
      copyText={copyText}
      portraitRetry={portraitRetry}
    />,
  );
  return { ...game, user, onOpenModels, copyText };
}

describe("Retrato da Nova Jornada não enviado", () => {
  const retry = (): PortraitRetry => ({
    file: new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], "rosto.png", { type: "image/png" }),
    crop: { x: 0.5, y: 0.5, zoom: 1 },
    reason: "O serviço não respondeu.",
  });

  it("avisa na tela e Tentar de novo envia o retrato (o aviso some)", async () => {
    const { user, api } = setup({}, READY, undefined, retry());
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("A Jornada foi criada, mas o retrato não foi enviado: O serviço não respondeu.");
    await user.click(within(alert).getByRole("button", { name: "Tentar de novo" }));
    await waitFor(() => expect(screen.queryByText(/o retrato não foi enviado/)).not.toBeInTheDocument());
    expect(api.calls.filter((c) => c.method === "PUT" && c.path.startsWith("/journeys/current/portrait"))).toHaveLength(1);
    expect(await screen.findByText("Retrato salvo")).toBeInTheDocument();
  });

  it("falha de novo: o aviso fica com o motivo novo; Escolher outro abre o retrato da ficha; Fechar dispensa", async () => {
    const { user } = setup(
      { portraitError: { status: 422, code: "formato_invalido", message: "x" } },
      READY,
      undefined,
      retry(),
    );
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText(/Este arquivo não é uma imagem PNG, JPEG ou WebP/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Escolher outro" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Fechar" }));
    expect(screen.queryByText(/o retrato não foi enviado/)).not.toBeInTheDocument();
  });
});

const sent = (api: ReturnType<typeof stubGame>["api"], path: string) => api.calls.filter((c) => c.method === "POST" && c.path === path);

describe("Jornada sem abertura", () => {
  it("mostra a preparação, desabilita a digitação e gera a abertura", async () => {
    const { user, api } = setup({ history: "vazia" });
    expect(await screen.findByRole("heading", { name: "A história ainda não começou" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Mensagem para o Narrador da Cena" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
    expect(screen.getByText("A Cena inicial aparece aqui, no primeiro arco.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Gerar abertura" }));
    expect(await screen.findByText(OPENING_TEXT)).toBeInTheDocument();
    expect(sent(api, "/journeys/current/opening")).toHaveLength(1);
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Mensagem para o Narrador da Cena" })).toBeEnabled());
    // A Cena inicial entra no primeiro arco, como a Cena em andamento.
    const arcs = screen.getByRole("navigation", { name: "Arcos e Cenas" });
    expect(await within(arcs).findByRole("button", { name: /A chegada 10.*em andamento/ })).toHaveAttribute("aria-current", "true");
  });

  it("sem modelo: aviso com caminho para a configuração e Gerar abertura desabilitado", async () => {
    const { user, onOpenModels } = setup({ history: "vazia" }, NO_MODEL);
    expect(await screen.findByRole("heading", { name: "Falta preparar o Narrador" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Gerar abertura" })).toBeDisabled();
    expect(screen.getByText(/O motor de IA ainda não foi baixado/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Configurar modelo" }));
    expect(onOpenModels).toHaveBeenCalled();
  });
});

describe("Em Cena", () => {
  it("página de pergaminho com a abertura, ferramentas do cabeçalho e ações da mensagem", async () => {
    const { user, copyText, api } = setup();
    const log = await screen.findByRole("log", { name: "Conversa da Cena" });
    expect(await within(log).findByText(OPENING_TEXT)).toBeInTheDocument();
    expect(screen.getByRole("main", { name: "Página da Cena" })).toHaveClass("surface-parchment");
    expect(screen.getByRole("heading", { name: /A chegada 1/ })).toBeInTheDocument();
    expect(screen.getByText("Um estranho procura o personagem")).toBeInTheDocument();
    const tools = screen.getByRole("toolbar", { name: "Ferramentas da Cena" });
    expect(within(tools).getByRole("button", { name: "Aduran (não entra na Cena)" })).toBeInTheDocument();
    expect(within(tools).getByRole("button", { name: "Log desta Cena" })).toBeInTheDocument();
    expect(within(tools).getByRole("button", { name: "Encerrar Cena" })).toBeInTheDocument();

    const msg = within(log).getByRole("article", { name: "Narrador" });
    const actions = within(msg).getByRole("group", { name: "Ações da mensagem" });
    await user.click(within(actions).getByRole("button", { name: "Copiar" }));
    expect(copyText).toHaveBeenCalledWith(OPENING_TEXT);
    expect(await screen.findByText("Mensagem copiada")).toBeInTheDocument();
    // A última resposta do Narrador pode ser regenerada (canal da Cena).
    await user.click(within(actions).getByRole("button", { name: "Regenerar" }));
    expect(await within(log).findByText("Outra versão.")).toBeInTheDocument();
    expect(api.calls).toContainEqual({ method: "POST", path: "/journeys/current/messages/regenerate", body: { channel: "cena" } });
  });

  it("renomeia a Cena pelo lápis (PATCH) e mostra o erro do serviço", async () => {
    const { user, api } = setup();
    await user.click(await screen.findByRole("button", { name: "Renomear a Cena" }));
    const input = screen.getByRole("textbox", { name: "Nome da Cena" });
    expect(input).toHaveValue("A chegada 1");
    await user.clear(input);
    await user.click(input);
    await user.paste("x".repeat(81));
    await user.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("O título deve ter de 1 a 80 caracteres.");
    await user.clear(input);
    await user.click(input);
    await user.paste("A carta da garça");
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("heading", { name: /A carta da garça/ })).toBeInTheDocument();
    expect(api.calls).toContainEqual({ method: "PATCH", path: "/journeys/current/scenes/1", body: { title: "A carta da garça" } });
    // A troca entra no Log da Cena.
    await user.click(screen.getByRole("button", { name: "Log desta Cena" }));
    expect(await screen.findByText(/Cena renomeada/)).toBeInTheDocument();
    expect(api.calls.some((c) => c.path === "/journeys/current/events?scene_id=1")).toBe(true);
  });

  it("Aduran durante a Cena: margem do cronista, envia channel fora_de_cena e volta à Cena", async () => {
    const { user, api } = setup();
    await screen.findByRole("log", { name: "Conversa da Cena" });
    await user.click(screen.getByRole("button", { name: "Aduran (não entra na Cena)" }));
    expect(screen.getByRole("main", { name: "Margem do cronista" })).toHaveClass("surface-margin");
    expect(screen.getByText("Dúvidas e regras. O que você fala aqui não entra na Cena.")).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "Mensagem para o Aduran" }), "Posso fugir?{Enter}");
    expect(await screen.findByText("O Aduran responde.")).toBeInTheDocument();
    expect(api.calls).toContainEqual({ method: "POST", path: "/journeys/current/messages", body: { content: "Posso fugir?", channel: "fora_de_cena" } });
    await user.click(screen.getByRole("button", { name: "Voltar à Cena" }));
    expect(await screen.findByRole("log", { name: "Conversa da Cena" })).toBeInTheDocument();
    expect(screen.queryByText("O Aduran responde.")).not.toBeInTheDocument();
  });

  it("encerrar a Cena pede confirmação e volta ao Aduran", async () => {
    const { user, api } = setup();
    await screen.findByRole("log", { name: "Conversa da Cena" });
    await user.click(screen.getByRole("button", { name: "Encerrar Cena" }));
    const dialog = screen.getByRole("dialog", { name: "Encerrar a Cena?" });
    await user.click(within(dialog).getByRole("button", { name: "Encerrar Cena" }));
    expect(await screen.findByRole("log", { name: "Conversa com o Aduran" })).toBeInTheDocument();
    expect(sent(api, "/journeys/current/scene/close")).toHaveLength(1);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("Fora de Cena", () => {
  it("arcos em ordem e Cena encerrada abre só para leitura, com o resumo", async () => {
    const { user } = setup({ history: "fora_de_cena" }, READY, (api) => {
      api.state.screen.scenes.push(sceneOf(2, { status: "encerrada", title: "Costas para o cais", summary: "Ajudou os barqueiros." }));
      api.state.screen.messages.push({ id: 3, channel: "cena", scene_id: 2, role: "narrador", content: "O cais fede a sal.", status: "concluida", created_at: "x" });
    });
    await screen.findByRole("log", { name: "Conversa com o Aduran" });
    const arcs = screen.getByRole("navigation", { name: "Arcos e Cenas" });
    expect(within(arcs).getByText("Arco 1")).toBeInTheDocument();
    expect(within(arcs).getByText("Vingar o irmão morto na Ponte Velha")).toBeInTheDocument();

    const cards = await waitFor(() => {
      const list = within(arcs).getAllByRole("button", { name: /encerrada/ });
      expect(list).toHaveLength(2);
      return list;
    });
    expect(cards.map((c) => c.textContent)).toEqual([expect.stringContaining("A chegada 1"), expect.stringContaining("Costas para o cais")]);

    await user.click(cards[1]!);
    expect(await screen.findByText("Cena encerrada. Você pode ler, mas não escrever.")).toBeInTheDocument();
    expect(await screen.findByText("O cais fede a sal.")).toBeInTheDocument();
    expect(screen.getByText("Ajudou os barqueiros.")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: /Mensagem/ })).not.toBeInTheDocument();
    const msg = screen.getByRole("article", { name: "Narrador" });
    expect(within(msg).queryByRole("button", { name: "Regenerar" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Voltar ao chat atual" }));
    expect(await screen.findByRole("log", { name: "Conversa com o Aduran" })).toBeInTheDocument();
  });

  it("o Aduran propõe uma Cena; Pedir outra troca a proposta e Agora não a recusa", async () => {
    const { user, api } = setup({ history: "fora_de_cena", propose: true });
    await screen.findByRole("log", { name: "Conversa com o Aduran" });
    await user.type(screen.getByRole("textbox", { name: "Mensagem para o Aduran" }), "Vou seguir os homens{Enter}");
    const card = await screen.findByRole("region", { name: "Proposta de Cena" });
    expect(within(card).getByText("Neblina no Porto Velho")).toBeInTheDocument();
    expect(within(card).getByText("lugar novo")).toBeInTheDocument();
    expect(within(card).getByText("Seguir os homens de capa cinzenta")).toBeInTheDocument();
    expect(within(card).getByText("Dois homens de capa cinzenta")).toBeInTheDocument();

    await user.click(within(card).getByRole("button", { name: "Pedir outra" }));
    expect(await within(screen.getByRole("region", { name: "Proposta de Cena" })).findByText("Outra Cena")).toBeInTheDocument();
    expect(sent(api, "/journeys/current/proposal/reroll")).toHaveLength(1);

    await user.click(within(screen.getByRole("region", { name: "Proposta de Cena" })).getByRole("button", { name: "Agora não" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Proposta de Cena" })).not.toBeInTheDocument());
    expect(sent(api, "/journeys/current/proposal/decline")).toHaveLength(1);
  });

  it("Começar a Cena aceita a proposta em SSE e abre a página da Cena nova", async () => {
    const { user, api } = setup({ history: "fora_de_cena", pendingProposal: true });
    const card = await screen.findByRole("region", { name: "Proposta de Cena" });
    await user.click(within(card).getByRole("button", { name: "Começar a Cena" }));
    expect(await screen.findByText("A neblina sobe do porto.")).toBeInTheDocument();
    expect(sent(api, "/journeys/current/proposal/accept")).toHaveLength(1);
    expect(await screen.findByRole("log", { name: "Conversa da Cena" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Neblina no Porto Velho/ })).toBeInTheDocument();
    expect(screen.getByText(/Becos do Porto Velho/)).toBeInTheDocument();
  });

  it("Log da Jornada mostra todos os eventos, do mais recente ao mais antigo", async () => {
    const { user, api } = setup({ history: "fora_de_cena" });
    await screen.findByRole("log", { name: "Conversa com o Aduran" });
    await user.click(screen.getByRole("button", { name: "Log da Jornada" }));
    const list = await screen.findByRole("list", { name: "Eventos da Jornada" });
    const items = within(list).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Cena encerrada");
    expect(items[1]).toHaveTextContent("Cena aberta");
    expect(api.calls.some((c) => c.path === "/journeys/current/events")).toBe(true);
  });
});

describe("Retrato", () => {
  it("mostra o erro do serviço em português ao enviar um arquivo inválido", async () => {
    const { user, api } = setup({ portraitError: { status: 422, code: "formato_invalido", message: "x" } });
    await user.click(await screen.findByRole("button", { name: "Trocar o retrato de Ilsa Corvalho" }));
    const dialog = screen.getByRole("dialog", { name: "Retrato do personagem" });
    const file = new File(["não é imagem"], "nota.png", { type: "image/png" });
    await user.upload(within(dialog).getByLabelText(/Escolher imagem do computador/), file);
    await user.click(within(dialog).getByRole("button", { name: "Usar este retrato" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Este arquivo não é uma imagem PNG, JPEG ou WebP.");
    expect(api.calls.some((c) => c.method === "PUT" && c.path.startsWith("/journeys/current/portrait?x=0.5&y=0.5&zoom=1"))).toBe(true);
  });

  it("salva o retrato e o mostra com o enquadramento", async () => {
    const created: string[] = [];
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => (created.push("u"), `blob:${created.length}`), revokeObjectURL: vi.fn() }));
    const { user, api } = setup();
    await user.click(await screen.findByRole("button", { name: "Trocar o retrato de Ilsa Corvalho" }));
    const dialog = screen.getByRole("dialog", { name: "Retrato do personagem" });
    const file = new File([new Uint8Array([137, 80, 78, 71])], "rosto.png", { type: "image/png" });
    await user.upload(within(dialog).getByLabelText(/Escolher imagem do computador/), file);
    await user.click(within(dialog).getByRole("button", { name: "Usar este retrato" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(await screen.findByText("Retrato salvo")).toBeInTheDocument();
    expect(api.state.screen.portrait?.crop).toEqual({ x: 0.5, y: 0.5, zoom: 1 });
    await waitFor(() => expect(api.calls.some((c) => c.method === "GET" && c.path === "/journeys/current/portrait")).toBe(true));
  });
});

describe("Pontos de retorno na Jornada aberta", () => {
  it("mostra o save padrão como linha atual, sem ações de ponto", async () => {
    const game = stubGame({ journeys: [summary()], returnPoints: [] });
    const snapshot = snapshotOf(summary());
    game.api.state.open = snapshot;
    const user = userEvent.setup();
    render(
      <JourneyScreen info={INFO} snapshot={snapshot} rules={RULES} engine={READY}
        onOpenModels={vi.fn()} onBackToMenu={vi.fn()} copyText={vi.fn(async () => undefined)}
        onPointLoaded={vi.fn()} />,
    );
    await user.click(await screen.findByRole("button", { name: "Opções" }));
    await user.click(screen.getByRole("menuitem", { name: "Pontos de retorno" }));
    const dialog = await screen.findByRole("dialog", { name: "Pontos de retorno" });
    expect(within(dialog).getByText("Jogando agora")).toBeInTheDocument();
    expect(within(dialog).getByText("Atual")).toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: /Carregar Jogando agora/ })).not.toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: /Excluir/ })).not.toBeInTheDocument();
  });
});

describe("Formatação do texto do chat", () => {
  it("fala com travessão e ação em itálico; o texto enviado e o copiado são os originais", async () => {
    const { user, api, copyText } = setup({}, READY, (a) => {
      a.state.screen.messages.push({
        id: 50, channel: "cena", scene_id: 1, role: "narrador", status: "concluida", created_at: "x",
        content: 'Osvaldo enxuga um copo. "Aqui ninguém come de graça." *Ele aponta o banco.* <b>negrito</b> & <script>x</script>',
      });
    });
    const log = await screen.findByRole("log", { name: "Conversa da Cena" });
    const narrator = (await within(log).findAllByRole("article", { name: "Narrador" })).at(-1)!;
    expect(within(narrator).getByText("— Aqui ninguém come de graça —").tagName).toBe("EM");
    expect(within(narrator).getByText("Ele aponta o banco.")).toHaveClass("msg__acao");
    // HTML do modelo é texto: nada vira elemento.
    expect(narrator.querySelector("b, script")).toBeNull();
    expect(narrator.textContent).toContain("<b>negrito</b> & <script>x</script>");
    expect(narrator.textContent).not.toContain('"');

    const text = 'Pego a maçã e digo "Tu é feio macho." Em seguida jogo a maçã nele.';
    const input = screen.getByRole("textbox", { name: "Mensagem para o Narrador da Cena" });
    await user.click(input);
    await user.paste(text);
    await user.keyboard("{Enter}");
    expect(api.calls).toContainEqual({ method: "POST", path: "/journeys/current/messages", body: { content: text, channel: "cena" } });
    const player = (await within(log).findAllByRole("article", { name: "Ilsa Corvalho" })).at(-1)!;
    expect(within(player).getByText("— Tu é feio macho —")).toHaveClass("msg__fala");
    // Sem marca, o texto do jogador conta como ação.
    expect(within(player).getByText("Pego a maçã e digo")).toHaveClass("msg__acao");
    expect(within(player).getByText("Em seguida jogo a maçã nele.")).toHaveClass("msg__acao");
    const actions = await within(player).findByRole("group", { name: "Ações da mensagem" });
    await user.click(within(actions).getByRole("button", { name: "Copiar" }));
    expect(copyText).toHaveBeenCalledWith(text);
  });

  it("o chat do Aduran mantém texto normal: sem marcas, sem menu / e sem Melhorar texto", async () => {
    const aduranText = 'Pode tentar. *O Aduran folheia o livro.* "A janela dá para o beco."';
    const { user, api } = setup({}, READY, (a) => {
      a.state.screen.messages.push({ id: 60, channel: "fora_de_cena", scene_id: null, role: "narrador", status: "concluida", created_at: "x", content: aduranText });
    });
    await screen.findByRole("log", { name: "Conversa da Cena" });
    await user.click(screen.getByRole("button", { name: "Aduran (não entra na Cena)" }));
    const log = await screen.findByRole("log", { name: "Conversa com o Aduran" });
    const narrator = await within(log).findByText(aduranText);
    expect(narrator.tagName).toBe("P");
    expect(log.querySelector(".msg__fala, .msg__acao, em")).toBeNull();

    const input = screen.getByRole("textbox", { name: "Mensagem para o Aduran" });
    expect(input).toHaveAccessibleDescription("Enter envia · Shift+Enter pula linha");
    expect(screen.queryByRole("button", { name: "Melhorar texto" })).not.toBeInTheDocument();
    await user.type(input, "Digo /");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await user.clear(input);
    const mine = 'Posso *pular* e gritar "socorro"?';
    await user.type(input, `${mine}{Enter}`);
    expect(api.calls).toContainEqual({ method: "POST", path: "/journeys/current/messages", body: { content: mine, channel: "fora_de_cena" } });
    const player = await within(log).findByText(mine);
    expect(player.tagName).toBe("P");
    expect(log.querySelector(".msg__fala, .msg__acao, em")).toBeNull();

    // De volta à Cena, o campo tem o menu e o Melhorar texto.
    await user.click(screen.getByRole("button", { name: "Voltar à Cena" }));
    expect(await screen.findByRole("button", { name: "Melhorar texto" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Mensagem para o Narrador da Cena" })).toHaveAccessibleDescription(
      "Enter envia · Shift+Enter pula linha · / para formatar",
    );
  });

  it("/ajuda abre a legenda das marcas", async () => {
    const { user } = setup();
    const input = await screen.findByRole("textbox", { name: "Mensagem para o Narrador da Cena" });
    expect(input).toHaveAccessibleDescription("Enter envia · Shift+Enter pula linha · / para formatar");
    await user.type(input, "/aj{Enter}");
    const dialog = await screen.findByRole("dialog", { name: "Formatação do texto" });
    expect(within(dialog).getByText("— Tu é feio —")).toHaveClass("msg__fala");
    expect(within(dialog).getByText("Você pega o envelope.")).toHaveClass("msg__acao");
    await user.click(within(dialog).getByRole("button", { name: "Fechar" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("Melhorar texto", () => {
  it("desabilitado com o campo vazio, com o motivo na dica", async () => {
    setup();
    const button = await screen.findByRole("button", { name: "Melhorar texto" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("title", "Escreva algo para melhorar");
  });

  it("desabilitado sem modelo carregado", async () => {
    const { user } = setup({}, NO_MODEL);
    await user.type(await screen.findByRole("textbox", { name: "Mensagem para o Narrador da Cena" }), "olho a porta");
    const button = screen.getByRole("button", { name: "Melhorar texto" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("title", "Sem modelo carregado");
  });

  it("aplica o texto melhorado sem enviar, com o aviso e Desfazer", async () => {
    let stream: ReturnType<typeof controlledSse> | null = null;
    const { user, api } = setup({
      improveResponse: (_body, init) => {
        stream = controlledSse(init.signal);
        return stream.response;
      },
    });
    const input = await screen.findByRole("textbox", { name: "Mensagem para o Narrador da Cena" });
    await user.type(input, 'olho a porta e digo "oi"');
    const button = screen.getByRole("button", { name: "Melhorar texto" });
    expect(button).toHaveAttribute("title", "Melhorar texto");
    await user.click(button);
    await waitFor(() => expect(stream).not.toBeNull());
    // Carregando: campo só leitura, envio indisponível.
    expect(await screen.findByText("O Narrador está melhorando o texto…")).toBeInTheDocument();
    expect(input).toHaveAttribute("readonly");
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
    stream!.push(sse("start", { id: "g1" }));
    stream!.push(sse("done", { reason: "completed", kind: "improve", result: { text: 'Olho a porta e digo "Oi."' } }));
    stream!.close();

    await waitFor(() => expect(input).toHaveValue('Olho a porta e digo "Oi."'));
    expect(screen.getByText(/Texto melhorado: revise antes de enviar\./)).toBeInTheDocument();
    expect(input).not.toHaveAttribute("readonly");
    expect(sent(api, "/narrator/improve")).toEqual([{ method: "POST", path: "/narrator/improve", body: { text: 'olho a porta e digo "oi"' } }]);
    expect(sent(api, "/journeys/current/messages")).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Desfazer" }));
    expect(input).toHaveValue('olho a porta e digo "oi"');
    expect(screen.queryByText(/Texto melhorado/)).not.toBeInTheDocument();
    expect(sent(api, "/journeys/current/messages")).toHaveLength(0);

    // Melhorar de novo e enviar: vai o texto melhorado, e o aviso some.
    stream = null;
    await user.click(screen.getByRole("button", { name: "Melhorar texto" }));
    await waitFor(() => expect(stream).not.toBeNull());
    stream!.push(sse("start", { id: "g2" }));
    stream!.push(sse("done", { reason: "completed", kind: "improve", result: { text: "Olho a porta." } }));
    stream!.close();
    await waitFor(() => expect(input).toHaveValue("Olho a porta."));
    await user.click(input);
    await user.keyboard("{Enter}");
    expect(api.calls).toContainEqual({ method: "POST", path: "/journeys/current/messages", body: { content: "Olho a porta.", channel: "cena" } });
    await waitFor(() => expect(screen.queryByText(/Texto melhorado/)).not.toBeInTheDocument());
  });

  it("editar o texto depois de melhorar tira o aviso", async () => {
    const { user } = setup();
    const input = await screen.findByRole("textbox", { name: "Mensagem para o Narrador da Cena" });
    await user.type(input, "olho");
    await user.click(screen.getByRole("button", { name: "Melhorar texto" }));
    await waitFor(() => expect(input).toHaveValue("olho (melhorado)"));
    await user.type(input, "!");
    expect(screen.queryByText(/Texto melhorado/)).not.toBeInTheDocument();
    expect(input).toHaveAccessibleDescription("Enter envia · Shift+Enter pula linha · / para formatar");
  });

  it("erro em português e o texto fica intacto", async () => {
    const { user, api } = setup({
      improveResponse: () =>
        sseResponse([
          sse("start", { id: "g" }),
          sse("error", { code: "proposta_invalida", message: "O Narrador não conseguiu melhorar o texto. Seu texto não mudou; tente de novo." }),
        ]),
    });
    const input = await screen.findByRole("textbox", { name: "Mensagem para o Narrador da Cena" });
    await user.type(input, "olho a porta");
    await user.click(screen.getByRole("button", { name: "Melhorar texto" }));
    expect(await screen.findByText("O Narrador não conseguiu melhorar o texto. Seu texto não mudou; tente de novo.")).toBeInTheDocument();
    expect(input).toHaveValue("olho a porta");
    expect(screen.queryByRole("button", { name: "Desfazer" })).not.toBeInTheDocument();
    expect(sent(api, "/journeys/current/messages")).toHaveLength(0);
  });

  it("sem modelo no serviço: a mensagem do motor", async () => {
    const { user } = setup({
      improveResponse: () => sseResponse([sse("start", { id: "g" }), sse("error", { code: "no_model", message: "x" })]),
    });
    await user.type(await screen.findByRole("textbox", { name: "Mensagem para o Narrador da Cena" }), "olho");
    await user.click(screen.getByRole("button", { name: "Melhorar texto" }));
    expect(await screen.findByText(/Nenhum modelo de IA escolhido\..*Seu texto não mudou\./)).toBeInTheDocument();
  });

  it("desabilitado durante a resposta do Narrador", async () => {
    let reply: ReturnType<typeof controlledSse> | null = null;
    const { user } = setup({
      narrate: (path, _body, init) => {
        if (path !== "/journeys/current/messages") return undefined;
        reply = controlledSse(init.signal);
        return reply.response;
      },
    });
    await screen.findByRole("log", { name: "Conversa da Cena" });
    const input = screen.getByRole("textbox", { name: "Mensagem para o Narrador da Cena" });
    await user.type(input, "Espero.{Enter}");
    await waitFor(() => expect(reply).not.toBeNull());
    reply!.push(sse("start", { id: "g" }));
    await user.type(input, "e depois?");
    const button = screen.getByRole("button", { name: "Melhorar texto" });
    await waitFor(() => expect(button).toHaveAttribute("title", "Aguarde o fim da resposta do Narrador"));
    expect(button).toBeDisabled();
    reply!.push(sse("done", { reason: "completed", message: null, proposal: null }));
    reply!.close();
    await waitFor(() => expect(screen.getByRole("button", { name: "Melhorar texto" })).toBeEnabled());
  });
});
