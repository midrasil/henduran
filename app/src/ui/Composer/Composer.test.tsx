import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { Composer, filterSlash, growTextArea, slashQuery, type ComposerImprove } from "./Composer";

function Harness({
  onSubmit,
  streaming = false,
  disabled = false,
  onStop,
  onFormatHelp,
  improve,
  initial = "",
}: {
  onSubmit: (text: string) => void;
  streaming?: boolean;
  disabled?: boolean;
  onStop?: () => void;
  onFormatHelp?: () => void;
  improve?: ComposerImprove;
  initial?: string;
}) {
  const [value, setValue] = useState(initial);
  return (
    <Composer
      id="c"
      label="Mensagem"
      value={value}
      onChange={setValue}
      onSubmit={() => {
        onSubmit(value);
        setValue("");
      }}
      streaming={streaming}
      disabled={disabled}
      {...(onStop ? { onStop } : {})}
      {...(onFormatHelp ? { onFormatHelp } : {})}
      {...(improve ? { improve } : {})}
    />
  );
}

describe("Composer", () => {
  it("começa com uma linha; Enter envia e Shift+Enter pula linha", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<Harness onSubmit={onSubmit} />);
    const input = screen.getByRole("textbox", { name: "Mensagem" });
    expect(input).toHaveAttribute("rows", "1");
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();

    await user.type(input, "linha 1{Shift>}{Enter}{/Shift}linha 2");
    expect(onSubmit).not.toHaveBeenCalled();
    expect(input).toHaveValue("linha 1\nlinha 2");

    await user.keyboard("{Enter}");
    expect(onSubmit).toHaveBeenCalledWith("linha 1\nlinha 2");
    expect(input).toHaveValue("");
  });

  it("não envia vazio nem só espaços", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<Harness onSubmit={onSubmit} />);
    await user.type(screen.getByRole("textbox"), "   {Enter}");
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("durante a resposta o ícone vira Parar", async () => {
    const user = userEvent.setup();
    const onStop = vi.fn();
    render(<Harness onSubmit={vi.fn()} streaming onStop={onStop} />);
    expect(screen.queryByRole("button", { name: "Enviar" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Parar" }));
    expect(onStop).toHaveBeenCalled();
  });

  it("desabilitado: sem digitação nem envio", () => {
    render(<Harness onSubmit={vi.fn()} disabled />);
    expect(screen.getByRole("textbox")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
  });

  it("cresce com o texto até o limite e depois rola", () => {
    const el = document.createElement("textarea");
    let scroll = 60;
    Object.defineProperty(el, "scrollHeight", { get: () => scroll });
    expect(growTextArea(el, 190)).toBe(60);
    expect(el.style.height).toBe("60px");
    expect(el.style.overflowY).toBe("hidden");
    scroll = 400;
    expect(growTextArea(el, 190)).toBe(190);
    expect(el.style.height).toBe("190px");
    expect(el.style.overflowY).toBe("auto");
  });

  it("a dica fala do menu de formatação", () => {
    render(<Harness onSubmit={vi.fn()} />);
    expect(screen.getByRole("textbox")).toHaveAccessibleDescription("Enter envia · Shift+Enter pula linha · / para formatar");
  });
});

describe('Composer: menu "/"', () => {
  it("abre com /, escolhe pelas setas e insere o par com o cursor no meio; Enter não envia", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<Harness onSubmit={onSubmit} onFormatHelp={vi.fn()} />);
    const input = screen.getByRole("textbox", { name: "Mensagem" });
    await user.type(input, "Digo /");
    const menu = screen.getByRole("listbox", { name: "Formatar o texto" });
    const options = within(menu).getAllByRole("option");
    expect(options.map((o) => o.textContent)).toEqual([
      "/falaAspas: aparece com travessão",
      "/açãoAsteriscos: aparece em itálico",
      "/ajudaComo funciona a formatação",
    ]);
    expect(input).toHaveAttribute("aria-controls", menu.id);
    expect(input).toHaveAttribute("aria-activedescendant", options[0]!.id);
    expect(options[0]).toHaveAttribute("aria-selected", "true");

    await user.keyboard("{ArrowDown}");
    expect(input).toHaveAttribute("aria-activedescendant", options[1]!.id);
    await user.keyboard("{ArrowUp}{ArrowUp}");
    expect(input).toHaveAttribute("aria-activedescendant", options[2]!.id);
    await user.keyboard("{ArrowDown}");
    expect(input).toHaveAttribute("aria-activedescendant", options[0]!.id);

    await user.keyboard("{Enter}");
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(input).toHaveValue('Digo ""');
    expect((input as HTMLTextAreaElement).selectionStart).toBe(6);
    await user.keyboard("Oi");
    expect(input).toHaveValue('Digo "Oi"');
    expect(input).not.toHaveAttribute("aria-activedescendant");
  });

  it("filtra conforme se digita (com ou sem acento) e Tab insere a ação", async () => {
    const user = userEvent.setup();
    render(<Harness onSubmit={vi.fn()} />);
    const input = screen.getByRole("textbox");
    await user.type(input, "/fa");
    expect(within(screen.getByRole("listbox")).getAllByRole("option").map((o) => o.textContent)).toEqual(["/falaAspas: aparece com travessão"]);
    await user.clear(input);
    await user.type(input, "Eu /aç");
    expect(within(screen.getByRole("listbox")).getAllByRole("option")).toHaveLength(1);
    await user.keyboard("{Tab}");
    expect(input).toHaveValue("Eu **");
    expect(input).toHaveFocus();
    expect((input as HTMLTextAreaElement).selectionStart).toBe(4);
    await user.keyboard("pulo");
    expect(input).toHaveValue("Eu *pulo*");
    await user.clear(input);
    await user.type(input, "/ac");
    expect(within(screen.getByRole("listbox")).getAllByRole("option").map((o) => o.textContent)).toEqual(["/açãoAsteriscos: aparece em itálico"]);
    // Sem nada que case, o menu fecha; "/" no meio de uma palavra não abre.
    await user.type(input, "x");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await user.type(input, " e/");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("Esc fecha o menu sem apagar nada; depois Enter volta a enviar", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<Harness onSubmit={onSubmit} />);
    const input = screen.getByRole("textbox");
    await user.type(input, "Olá /");
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(input).toHaveValue("Olá /");
    await user.keyboard("{Enter}");
    expect(onSubmit).toHaveBeenCalledWith("Olá /");
  });

  it("ajuda tira o /ajuda do texto e chama a legenda; sem legenda, o item não aparece", async () => {
    const user = userEvent.setup();
    const onFormatHelp = vi.fn();
    const { unmount } = render(<Harness onSubmit={vi.fn()} onFormatHelp={onFormatHelp} />);
    await user.type(screen.getByRole("textbox"), "Texto /aj{Enter}");
    expect(onFormatHelp).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("textbox")).toHaveValue("Texto ");
    unmount();
    render(<Harness onSubmit={vi.fn()} />);
    await user.type(screen.getByRole("textbox"), "/");
    expect(within(screen.getByRole("listbox")).queryByText("/ajuda")).not.toBeInTheDocument();
  });

  it("clicar numa opção insere o par", async () => {
    const user = userEvent.setup();
    render(<Harness onSubmit={vi.fn()} />);
    await user.type(screen.getByRole("textbox"), "/");
    await user.click(screen.getByRole("option", { name: /ação/ }));
    expect(screen.getByRole("textbox")).toHaveValue("**");
  });

  it("consulta e filtro puros", () => {
    expect(slashQuery("Digo /fa", 8)).toEqual({ from: 5, query: "fa" });
    expect(slashQuery("/", 1)).toEqual({ from: 0, query: "" });
    expect(slashQuery("e/fa", 4)).toBeNull();
    expect(slashQuery("/fa x", 5)).toBeNull();
    expect(filterSlash("ac").map((i) => i.id)).toEqual(["acao"]);
    expect(filterSlash("AJ").map((i) => i.id)).toEqual(["ajuda"]);
    expect(filterSlash("z")).toEqual([]);
  });
});

describe("Composer: Melhorar texto", () => {
  const improve = (patch: Partial<ComposerImprove> = {}): ComposerImprove => ({ onClick: vi.fn(), disabledReason: null, busy: false, ...patch });

  it("só ícone, à esquerda do enviar, com nome acessível e o motivo quando desabilitado", async () => {
    const user = userEvent.setup();
    const props = improve();
    const { rerender } = render(<Harness onSubmit={vi.fn()} improve={props} initial="oi" />);
    const button = screen.getByRole("button", { name: "Melhorar texto" });
    expect(button).toHaveAttribute("title", "Melhorar texto");
    expect(button.textContent).toBe("");
    const buttons = screen.getAllByRole("button");
    expect(buttons.indexOf(button)).toBe(buttons.indexOf(screen.getByRole("button", { name: "Enviar" })) - 1);
    await user.click(button);
    expect(props.onClick).toHaveBeenCalledTimes(1);

    rerender(<Harness onSubmit={vi.fn()} improve={improve({ disabledReason: "Sem modelo carregado" })} initial="oi" />);
    expect(screen.getByRole("button", { name: "Melhorar texto" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Melhorar texto" })).toHaveAttribute("title", "Sem modelo carregado");
  });

  it("trabalhando: campo só leitura, envio indisponível e Enter não envia", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<Harness onSubmit={onSubmit} improve={improve({ busy: true })} initial="oi" />);
    const input = screen.getByRole("textbox");
    expect(input).toHaveAttribute("readonly");
    const button = screen.getByRole("button", { name: "Melhorar texto" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
    await user.click(input);
    await user.keyboard("{Enter}");
    expect(onSubmit).not.toHaveBeenCalled();
  });
});
