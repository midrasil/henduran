import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { Button, PixelIcon, type ButtonVariant, type PixelIconName } from "../../ui";

/* Peças da coluna da esquerda da tela Modelos (docs/ui-ux/14-modelos.md, seção 11): o campo de
   busca com lupa e X, os botões só com ícone (nome na dica e no rótulo acessível) e o menu que
   abre de um botão (o funil dos filtros e o + de Adicionar skill). */

export interface SearchBoxProps {
  id: string;
  label: string;
  value: string;
  placeholder?: string;
  onChange: (value: string) => void;
  /** Enter no campo (por exemplo, Buscar online). */
  onSubmit?: () => void;
  /** Chamado depois de limpar pelo X (o campo recebe o foco de volta). */
  onClear?: () => void;
}

/** Campo de busca com a lupa dentro e o X para limpar. */
export function SearchBox({ id, label, value, placeholder, onChange, onSubmit, onClear }: SearchBoxProps) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className="mdl-sbox">
      <span className="mdl-sbox__icon" aria-hidden="true">
        <PixelIcon name="search" />
      </span>
      <input
        ref={input}
        id={id}
        type="search"
        className="mdl-sbox__input"
        aria-label={label}
        value={value}
        maxLength={100}
        autoComplete="off"
        spellCheck={false}
        placeholder={placeholder}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && onSubmit) {
            event.preventDefault();
            onSubmit();
          } else if (event.key === "Escape" && value) {
            event.preventDefault();
            onChange("");
            onClear?.();
          }
        }}
      />
      {value ? (
        <button
          type="button"
          className="mdl-sbox__clear"
          aria-label="Limpar a busca"
          title="Limpar a busca"
          onClick={() => {
            onChange("");
            onClear?.();
            input.current?.focus();
          }}
        >
          <PixelIcon name="cross" />
        </button>
      ) : null}
    </div>
  );
}

export interface IconButtonProps {
  /** Nome do botão: rótulo acessível e dica (`title`). */
  label: string;
  /** Dica mais longa, se houver (o rótulo continua `label`). */
  tip?: string;
  icon: PixelIconName;
  variant?: ButtonVariant;
  loading?: boolean;
  disabled?: boolean;
  onClick: () => void;
}

/** Botão só com ícone; o nome aparece na dica e no rótulo de acessibilidade. */
export function IconButton({ label, tip, icon, variant = "secondary", loading, disabled, onClick }: IconButtonProps) {
  return (
    <Button
      variant={variant}
      className="mdl-ibtn"
      aria-label={label}
      title={tip ?? label}
      loading={loading ?? false}
      disabled={disabled}
      onClick={onClick}
    >
      <PixelIcon name={icon} />
    </Button>
  );
}

export interface MenuButtonProps {
  /** Nome do botão (rótulo acessível e dica). */
  label: string;
  icon: PixelIconName;
  variant?: ButtonVariant;
  /** Número no selo do botão (por exemplo, filtros ativos); 0 esconde o selo. */
  badge?: number;
  /** Texto do selo para leitores de tela (por exemplo, "2 filtros ativos"). */
  badgeText?: string;
  /** Rótulo acessível do menu. */
  menuLabel: string;
  /** Conteúdo do menu; `close` fecha e devolve o foco ao botão. */
  children: (close: () => void) => ReactNode;
}

/**
 * Botão só com ícone que abre um menu (`role="menu"`): o foco vai para o primeiro item, as setas
 * percorrem os itens, Esc fecha e devolve o foco ao botão, e clicar fora fecha.
 */
export function MenuButton({ label, icon, variant = "secondary", badge = 0, badgeText, menuLabel, children }: MenuButtonProps) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);

  const close = () => {
    setOpen(false);
    button.current?.focus();
  };

  useEffect(() => {
    if (!open) return;
    menu.current?.querySelector<HTMLElement>("[role^=menuitem]:not([disabled])")?.focus();
    const onDown = (event: MouseEvent) => {
      const target = event.target as Node;
      if (!menu.current?.contains(target) && !button.current?.contains(target)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const items = [...(menu.current?.querySelectorAll<HTMLElement>("[role^=menuitem]:not([disabled])") ?? [])];
    const at = items.indexOf(document.activeElement as HTMLElement);
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      close();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!items.length) return;
      const next = (at + (event.key === "ArrowDown" ? 1 : items.length - 1)) % items.length;
      items[next]?.focus();
    } else if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      items[event.key === "Home" ? 0 : items.length - 1]?.focus();
    } else if (event.key === "Tab") {
      setOpen(false);
    }
  };

  return (
    <div className="mdl-menu-wrap">
      <Button
        ref={button}
        variant={variant}
        className={`mdl-ibtn${badge ? " mdl-ibtn--on" : ""}`}
        aria-label={badge && badgeText ? `${label} (${badgeText})` : label}
        title={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? `${id}-menu` : undefined}
        onClick={() => setOpen((v) => !v)}
      >
        <PixelIcon name={icon} />
        {badge ? (
          <span className="mdl-ibtn__badge" aria-hidden="true">
            {badge}
          </span>
        ) : null}
      </Button>
      {open ? (
        <div id={`${id}-menu`} ref={menu} className="mdl-menu" role="menu" aria-label={menuLabel} onKeyDown={onKeyDown}>
          {children(close)}
        </div>
      ) : null}
    </div>
  );
}

/** Título de um grupo dentro do menu (não é um item). */
export function MenuHeading({ children }: { children: ReactNode }) {
  return (
    <p className="mdl-menu__heading" role="presentation">
      {children}
    </p>
  );
}

/** Opção de escolha única do menu (`menuitemradio`). */
export function MenuRadio({ checked, onSelect, children }: { checked: boolean; onSelect: () => void; children: ReactNode }) {
  return (
    <button type="button" role="menuitemradio" aria-checked={checked} className="mdl-menu__item mdl-menu__opt" onClick={onSelect}>
      <span className="mdl-menu__dot" aria-hidden="true" />
      {children}
    </button>
  );
}

/** Opção liga/desliga do menu (`menuitemcheckbox`). */
export function MenuCheck({ checked, onToggle, children }: { checked: boolean; onToggle: () => void; children: ReactNode }) {
  return (
    <button type="button" role="menuitemcheckbox" aria-checked={checked} className="mdl-menu__item mdl-menu__opt" onClick={onToggle}>
      <span className="mdl-menu__dot mdl-menu__dot--sq" aria-hidden="true" />
      {children}
    </button>
  );
}

/** Ação comum do menu (`menuitem`). */
export function MenuAction({ onSelect, disabled, children }: { onSelect: () => void; disabled?: boolean; children: ReactNode }) {
  return (
    <button type="button" role="menuitem" className="mdl-menu__item" disabled={disabled} onClick={onSelect}>
      {children}
    </button>
  );
}
