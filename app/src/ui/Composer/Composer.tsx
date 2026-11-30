import {
  forwardRef,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
  type ChangeEvent,
  type KeyboardEvent,
  type ReactNode,
} from "react";

import { PixelIcon } from "../icons";

import "./Composer.css";

/** Botão Melhorar texto (só ícone, à esquerda do enviar). Quem chama decide quando pode e faz o pedido. */
export interface ComposerImprove {
  onClick: () => void;
  /** Motivo de estar desabilitado (vira a dica); `null` habilita. */
  disabledReason: string | null;
  /** O modelo está reescrevendo: o campo fica só leitura e o envio, indisponível. */
  busy: boolean;
}

export interface ComposerProps {
  id: string;
  value: string;
  onChange: (value: string) => void;
  /** Enter ou o ícone de enviar. */
  onSubmit: () => void;
  /** Durante a resposta, o ícone vira parar. */
  onStop?: () => void;
  streaming?: boolean;
  disabled?: boolean;
  placeholder?: string;
  /** Rótulo acessível do campo. */
  label: string;
  /** Dica abaixo do campo (padrão: os atalhos). Anunciada ao mudar. */
  hint?: ReactNode;
  /** Altura máxima em px antes de rolar (padrão 190). */
  maxHeight?: number;
  className?: string;
  /** Menu "/" com as marcas de fala e ação (padrão: ligado). */
  formatting?: boolean;
  /** Item "ajuda" do menu "/": mostra a legenda das marcas. Sem ele, o item não aparece. */
  onFormatHelp?: () => void;
  improve?: ComposerImprove;
}

export const COMPOSER_MAX_HEIGHT = 190;
export const COMPOSER_HINT = "Enter envia · Shift+Enter pula linha";
export const COMPOSER_FORMAT_HINT = `${COMPOSER_HINT} · / para formatar`;

/** Ajusta a altura do campo ao texto, até `max` (depois rola). Por CSSOM, permitido pela CSP. */
export function growTextArea(el: HTMLTextAreaElement, max = COMPOSER_MAX_HEIGHT): number {
  el.style.setProperty("height", "auto");
  const height = Math.min(el.scrollHeight, max);
  if (height > 0) el.style.setProperty("height", `${height}px`);
  else el.style.removeProperty("height");
  el.style.setProperty("overflow-y", el.scrollHeight > max ? "auto" : "hidden");
  return height;
}

/* ------------------------------------------------------------------ menu "/" */

export interface SlashItem {
  id: "fala" | "acao" | "ajuda";
  name: string;
  description: string;
  /** Par de marcas inserido (o cursor fica no meio); sem par, é a ajuda. */
  pair?: string;
}

export const SLASH_ITEMS: readonly SlashItem[] = [
  { id: "fala", name: "fala", description: "Aspas: aparece com travessão", pair: '""' },
  { id: "acao", name: "ação", description: "Asteriscos: aparece em itálico", pair: "**" },
  { id: "ajuda", name: "ajuda", description: "Como funciona a formatação" },
];

const fold = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

/** "/" digitado no início ou depois de um espaço, com o filtro até o cursor (`/fa`, `/aç`). */
export function slashQuery(text: string, caret: number): { from: number; query: string } | null {
  const m = /(^|\s)\/([\p{L}]*)$/u.exec(text.slice(0, caret));
  if (!m) return null;
  return { from: caret - m[2]!.length - 1, query: m[2]! };
}

export function filterSlash(query: string, items: readonly SlashItem[] = SLASH_ITEMS): SlashItem[] {
  const q = fold(query);
  return items.filter((item) => fold(item.name).startsWith(q));
}

interface SlashState {
  from: number;
  items: SlashItem[];
  index: number;
}

/**
 * Campo de escrita do chat: começa com uma linha e cresce com o texto ou com
 * Shift+Enter, até um limite, e depois rola. Enter envia. O envio é um ícone
 * dentro do campo, que vira parar durante a resposta.
 *
 * Digitar "/" abre o menu de formatação (fala, ação e ajuda): setas escolhem, Enter ou Tab
 * inserem, Esc fecha; a lista filtra conforme se digita. Com o menu aberto, Enter não envia.
 * O foco fica no campo, e a opção ativa é indicada por `aria-activedescendant`.
 */
export const Composer = forwardRef<HTMLTextAreaElement | null, ComposerProps>(function Composer(
  {
    id,
    value,
    onChange,
    onSubmit,
    onStop,
    streaming = false,
    disabled = false,
    placeholder,
    label,
    hint,
    maxHeight = COMPOSER_MAX_HEIGHT,
    className,
    formatting = true,
    onFormatHelp,
    improve,
  },
  forwarded,
) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useImperativeHandle(forwarded, () => ref.current as HTMLTextAreaElement);
  const [slash, setSlash] = useState<SlashState | null>(null);
  const caret = useRef<number | null>(null);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    growTextArea(el, maxHeight);
    if (caret.current !== null) {
      el.setSelectionRange(caret.current, caret.current);
      caret.current = null;
    }
  }, [value, maxHeight]);

  const improving = improve?.busy ?? false;
  const canSend = !disabled && !streaming && !improving && value.trim().length > 0;
  const items = onFormatHelp ? SLASH_ITEMS : SLASH_ITEMS.filter((i) => i.id !== "ajuda");
  const menuId = `${id}-formatar`;
  const optionId = (i: number) => `${menuId}-${i}`;
  const open = slash !== null && !disabled;

  const updateSlash = (text: string, at: number) => {
    if (!formatting) return;
    const found = slashQuery(text, at);
    const list = found ? filterSlash(found.query, items) : [];
    if (!found || list.length === 0) {
      setSlash(null);
      return;
    }
    setSlash((prev) => ({ from: found.from, items: list, index: Math.min(prev?.index ?? 0, list.length - 1) }));
  };

  const pick = (item: SlashItem) => {
    const el = ref.current;
    if (!el || !slash) return;
    const to = el.selectionStart ?? value.length;
    const insert = item.pair ?? "";
    caret.current = slash.from + insert.length / 2;
    setSlash(null);
    onChange(value.slice(0, slash.from) + insert + value.slice(to));
    el.focus();
    if (!item.pair) onFormatHelp?.();
  };

  const onInput = (event: ChangeEvent<HTMLTextAreaElement>) => {
    onChange(event.target.value);
    updateSlash(event.target.value, event.target.selectionStart ?? event.target.value.length);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (open && slash) {
      const n = slash.items.length;
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const step = event.key === "ArrowDown" ? 1 : n - 1;
        setSlash({ ...slash, index: (slash.index + step) % n });
        return;
      }
      if ((event.key === "Enter" || event.key === "Tab") && !event.nativeEvent.isComposing) {
        event.preventDefault();
        pick(slash.items[slash.index]!);
        return;
      }
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        setSlash(null);
        return;
      }
      if (event.key === "ArrowLeft" || event.key === "ArrowRight" || event.key === "Home" || event.key === "End") {
        setSlash(null);
      }
    }
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      if (canSend) onSubmit();
    }
  };

  const defaultHint = formatting ? COMPOSER_FORMAT_HINT : COMPOSER_HINT;
  const hintContent = hint === undefined ? (disabled ? "" : defaultHint) : hint;
  const hasHint = hintContent !== null && hintContent !== "" && hintContent !== false;
  const hintId = `${id}-hint`;

  return (
    <div className={["composer", disabled ? "composer--off" : "", className ?? ""].filter(Boolean).join(" ")}>
      {open && slash ? (
        <ul className="composer__slash" id={menuId} role="listbox" aria-label="Formatar o texto">
          {slash.items.map((item, i) => (
            <li
              key={item.id}
              id={optionId(i)}
              role="option"
              aria-selected={i === slash.index}
              className="composer__slash-item"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(item)}
            >
              <b>/{item.name}</b>
              <span>{item.description}</span>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="composer__field">
        <textarea
          id={id}
          ref={ref}
          rows={1}
          className="composer__input"
          value={value}
          disabled={disabled}
          readOnly={improving}
          placeholder={placeholder}
          aria-label={label}
          aria-describedby={hasHint ? hintId : undefined}
          aria-controls={open ? menuId : undefined}
          aria-activedescendant={open && slash ? optionId(slash.index) : undefined}
          aria-busy={improving || undefined}
          onChange={onInput}
          onKeyDown={onKeyDown}
          onBlur={() => setSlash(null)}
        />
        {improve ? (
          <button
            type="button"
            className={`composer__send composer__improve${improving ? " composer__improve--busy" : ""}`}
            aria-label="Melhorar texto"
            title={improving ? "Melhorando o texto…" : improve.disabledReason ?? "Melhorar texto"}
            aria-busy={improving || undefined}
            disabled={disabled || improving || improve.disabledReason !== null}
            onClick={improve.onClick}
          >
            <PixelIcon name="wand" />
          </button>
        ) : null}
        {streaming ? (
          <button type="button" className="composer__send" aria-label="Parar" data-tip="Parar" onClick={onStop}>
            <PixelIcon name="stop" />
          </button>
        ) : (
          <button type="button" className="composer__send" aria-label="Enviar" data-tip="Enviar" disabled={!canSend} onClick={onSubmit}>
            <PixelIcon name="send" />
          </button>
        )}
      </div>
      {hasHint ? (
        <p id={hintId} className="composer__hint" aria-live="polite">
          {hintContent}
        </p>
      ) : null}
    </div>
  );
});
