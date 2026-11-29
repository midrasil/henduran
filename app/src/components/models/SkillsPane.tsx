import { useEffect, useId, useRef, useState } from "react";

import type { BackendInfo } from "../../api/backend";
import { pickFolder as defaultPickFolder, type FolderPicker } from "../../api/folderPicker";
import {
  fetchSkill,
  removeSkill,
  setSkillEnabled,
  type SkillDetail,
  type SkillSummary,
  type SkillsResponse,
} from "../../api/skills";
import { Badge, Button, Dialog, ListCard, PixelIcon, TextField } from "../../ui";
import { SkillFilesList, SkillImportDialog, type SkillImportRequest } from "./SkillImportDialog";
import {
  describe,
  matchesWords,
  plural,
  SKILLS_NOTE,
  skillLicense,
  skillOriginLabel,
  type SkillsFilter,
} from "./modelsText";

/** Cartões mostrados de cada vez (o acervo tem 520 skills). */
export const SKILLS_PAGE = 60;

export interface SkillsPaneProps {
  info: BackendInfo;
  skills: SkillsResponse | null;
  error: string | null;
  /** Recarrega a lista (depois de ativar, importar ou remover). */
  onReload: () => Promise<void>;
  copyText: (text: string) => Promise<void>;
  /** Seletor de pasta do Windows (injetável nos testes). */
  pickFolder?: FolderPicker;
}

type DetailState = { kind: "loading"; id: string } | { kind: "done"; skill: SkillDetail } | { kind: "error"; id: string; message: string };

/**
 * Aba **Skills** (docs/ui-ux/14-modelos.md, seção 4): o acervo do sistema (Caliope) e as skills
 * importadas, com filtros, busca, a caixa "Ocultar conteúdo adulto (+18)" (sem padrão marcado),
 * Ativar/Desativar (só a **disponibilidade**; a escolha por Cena virá na tela da Jornada), detalhes
 * e a importação. Scripts nunca são executados.
 */
export function SkillsPane({ info, skills, error, onReload, copyText, pickFolder = defaultPickFolder }: SkillsPaneProps) {
  const ids = useId();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<SkillsFilter>("todas");
  const [hideAdult, setHideAdult] = useState(false);
  const [shown, setShown] = useState(SKILLS_PAGE);
  const [pending, setPending] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const [importing, setImporting] = useState<SkillImportRequest | null>(null);
  const [detail, setDetail] = useState<DetailState | null>(null);
  const [removing, setRemoving] = useState<{ skill: SkillSummary; sending: boolean } | null>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const listHeading = useRef<HTMLHeadingElement>(null);
  const cancelRemoveRef = useRef<HTMLButtonElement>(null);

  useEffect(() => setShown(SKILLS_PAGE), [query, filter, hideAdult]);

  useEffect(() => {
    if (!menuOpen) return;
    const first = menuRef.current?.querySelector<HTMLButtonElement>("[role=menuitem]");
    first?.focus();
    const onDown = (event: MouseEvent) => {
      if (!menuRef.current?.contains(event.target as Node) && event.target !== addButton.current) setMenuOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [menuOpen]);

  if (error && !skills) return <p className="text-danger">Não foi possível listar as skills: {error}</p>;
  if (!skills) return <p className="hint">Carregando as skills…</p>;

  const all = skills.skills;
  const max = skills.max_active;
  const base = all.filter((s) => !(hideAdult && s.adult));
  const active = all.filter((s) => s.enabled).length;
  const inFilter = (s: SkillSummary, f: SkillsFilter) =>
    f === "todas" || (f === "ativas" && s.enabled) || (f === "sistema" && s.source === "sistema") || (f === "importadas" && s.source === "importada");
  const filters: [SkillsFilter, string][] = [
    ["todas", "Todas"],
    ["ativas", "Ativas"],
    ["sistema", "Do sistema"],
    ["importadas", "Importadas"],
  ];
  const list = base.filter(
    (s) => inFilter(s, filter) && (!query.trim() || matchesWords(`${s.name} ${s.folder} ${s.description} ${s.tags.join(" ")}`, query)),
  );
  const visible = list.slice(0, shown);

  /* ------------------------------------------------------------ ações */
  const toggle = async (skill: SkillSummary) => {
    setActionError(null);
    setPending(skill.id);
    try {
      const out = await setSkillEnabled(info, skill.id, !skill.enabled);
      await onReload();
      setNotice(
        out.enabled
          ? out.over_limit
            ? `${skill.name} ativada. Agora são ${out.active} skills ativas; cada Cena usa até ${out.max_active}.`
            : `${skill.name} ativada.`
          : `${skill.name} desativada.`,
      );
      if (detail?.kind === "done" && detail.skill.id === skill.id) setDetail({ kind: "done", skill: { ...detail.skill, enabled: out.enabled } });
    } catch (err) {
      setActionError(describe(err));
    } finally {
      setPending(null);
    }
  };

  const openDetail = async (id: string) => {
    setDetail({ kind: "loading", id });
    try {
      setDetail({ kind: "done", skill: await fetchSkill(info, id) });
    } catch (err) {
      setDetail({ kind: "error", id, message: describe(err) });
    }
  };

  const confirmRemove = async (skill: SkillSummary) => {
    setActionError(null);
    setRemoving({ skill, sending: true });
    try {
      await removeSkill(info, skill.id);
      setNotice(`${skill.name} foi removida.`);
      setDetail(null);
      await onReload();
      requestAnimationFrame(() => listHeading.current?.focus());
    } catch (err) {
      setActionError(describe(err));
    } finally {
      setRemoving(null);
    }
  };

  const startImport = async (mode: "github" | "pasta") => {
    setMenuOpen(false);
    setActionError(null);
    if (mode === "github") {
      setImporting({ mode });
      return;
    }
    let picked: string | null | undefined;
    try {
      picked = await pickFolder("Escolha a pasta da skill");
    } catch {
      picked = undefined;
    }
    if (picked === null) return;
    setImporting(picked === undefined ? { mode } : { mode, path: picked });
  };

  const detailSkill = detail?.kind === "done" ? detail.skill : null;

  return (
    <div className="mdl-pane-body">
      <p>
        {SKILLS_NOTE} Cada Cena usa até <b>{max} skills ativas</b> ao mesmo tempo; aqui você define quais ficam
        disponíveis.
      </p>

      <div className="mdl-skill-bar">
        <TextField
          id={`${ids}-q`}
          className="mdl-skill-bar__search"
          label="Buscar skill"
          type="search"
          value={query}
          maxLength={100}
          autoComplete="off"
          placeholder="Nome ou assunto: noir, taverna, combate…"
          onChange={(event) => setQuery(event.target.value)}
        />
        <div className="mdl-menu-wrap">
          <Button
            ref={addButton}
            variant="primary"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            aria-controls={`${ids}-menu`}
            onClick={() => setMenuOpen((v) => !v)}
          >
            <PixelIcon name="plus" /> Adicionar skill
          </Button>
          {menuOpen ? (
            <div
              id={`${ids}-menu`}
              ref={menuRef}
              className="mdl-menu"
              role="menu"
              aria-label="Adicionar skill"
              onKeyDown={(event) => {
                const items = [...(menuRef.current?.querySelectorAll<HTMLButtonElement>("[role=menuitem]") ?? [])];
                const at = items.indexOf(document.activeElement as HTMLButtonElement);
                if (event.key === "Escape") {
                  setMenuOpen(false);
                  addButton.current?.focus();
                } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                  event.preventDefault();
                  const next = (at + (event.key === "ArrowDown" ? 1 : items.length - 1)) % items.length;
                  items[next]?.focus();
                }
              }}
            >
              <button type="button" role="menuitem" className="mdl-menu__item" onClick={() => void startImport("github")}>
                Importar do skills.sh ou do GitHub…
              </button>
              <button type="button" role="menuitem" className="mdl-menu__item" onClick={() => void startImport("pasta")}>
                Importar de uma pasta…
              </button>
            </div>
          ) : null}
        </div>
      </div>

      <div className="mdl-chips">
        <div className="mdl-chips__group" role="group" aria-labelledby={`${ids}-filter`}>
          <span id={`${ids}-filter`} className="mdl-chips__label">
            Filtro:
          </span>
          {filters.map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`mdl-chip${filter === key ? " mdl-chip--on" : ""}`}
              aria-pressed={filter === key}
              onClick={() => setFilter(key)}
            >
              {filter === key ? <PixelIcon name="check" /> : null}
              {label} <b>{base.filter((s) => inFilter(s, key)).length}</b>
            </button>
          ))}
        </div>
        <label className="check">
          <input type="checkbox" checked={hideAdult} onChange={(event) => setHideAdult(event.target.checked)} />
          Ocultar conteúdo adulto (+18)
        </label>
      </div>

      {active > max ? (
        <p className="callout callout--warn" role="status">
          Você tem {active} skills ativas. Cada Cena usa até {max} ao mesmo tempo: as ativas ficam disponíveis e a escolha
          por Cena será feita na tela da Jornada.
        </p>
      ) : null}
      {actionError ? (
        <p className="callout callout--danger" role="alert">
          Erro: {actionError}
        </p>
      ) : null}
      <p className="visually-hidden" aria-live="polite">
        {notice}
      </p>

      <section className="mdl-section" aria-labelledby={`${ids}-list`}>
        <h3 id={`${ids}-list`} ref={listHeading} tabIndex={-1} className="mdl-section__title">
          Skills ({list.length})
        </h3>
        {visible.length ? (
          <ul className="card-list" aria-label="Skills">
            {visible.map((s) => (
              <SkillCard
                key={s.id}
                ids={ids}
                skill={s}
                busy={pending !== null}
                pending={pending === s.id}
                onToggle={() => void toggle(s)}
                onDetail={() => void openDetail(s.id)}
                onRemove={() => setRemoving({ skill: s, sending: false })}
              />
            ))}
          </ul>
        ) : (
          <p className="hint">Nenhuma skill combina com o filtro.</p>
        )}
        {list.length > visible.length ? (
          <div className="actions">
            <Button onClick={() => setShown((n) => n + SKILLS_PAGE)}>Mostrar mais {Math.min(SKILLS_PAGE, list.length - visible.length)}</Button>
          </div>
        ) : null}
        <p className="mdl-note">
          Mostrando {visible.length.toLocaleString("pt-BR")} de {list.length.toLocaleString("pt-BR")}. O acervo do sistema vem do
          Caliope; as licenças de cada skill são mostradas e preservadas.
        </p>
      </section>

      <SkillImportDialog
        info={info}
        request={importing}
        onClose={() => setImporting(null)}
        copyText={copyText}
        returnFocusRef={addButton}
        onImported={(skill) => {
          setImporting(null);
          setFilter("importadas");
          setQuery("");
          setNotice(`${skill.name} importada. Ela está desativada: ative quando quiser.`);
          void onReload();
        }}
      />

      <Dialog
        open={detail !== null}
        size="wide"
        title={detailSkill ? detailSkill.name : "Detalhes da skill"}
        onClose={() => setDetail(null)}
        returnFocusRef={listHeading}
        actions={
          <>
            {detailSkill ? (
              <Button
                variant={detailSkill.enabled ? "secondary" : "primary"}
                loading={pending === detailSkill.id}
                disabled={pending !== null}
                onClick={() => void toggle(detailSkill)}
              >
                {detailSkill.enabled ? "Desativar" : "Ativar"}
              </Button>
            ) : null}
            {detailSkill?.removable ? (
              <Button
                variant="danger"
                onClick={() => {
                  setDetail(null);
                  setRemoving({ skill: detailSkill, sending: false });
                }}
              >
                Remover
              </Button>
            ) : null}
            <Button onClick={() => setDetail(null)}>Fechar</Button>
          </>
        }
      >
        {detail?.kind === "loading" ? <p className="hint">Carregando…</p> : null}
        {detail?.kind === "error" ? (
          <p className="callout callout--danger" role="alert">
            Não foi possível abrir a skill: {detail.message}
          </p>
        ) : null}
        {detailSkill ? <SkillDetailBody skill={detailSkill} /> : null}
      </Dialog>

      <Dialog
        open={removing !== null}
        tone="danger"
        title={`Remover ${removing?.skill.name ?? ""}?`}
        description={<p>A pasta desta skill importada será apagada. Para usar de novo, será preciso importar outra vez.</p>}
        onClose={() => {
          if (!removing?.sending) setRemoving(null);
        }}
        dismissible={!removing?.sending}
        initialFocusRef={cancelRemoveRef}
        returnFocusRef={listHeading}
        actions={
          <>
            <Button ref={cancelRemoveRef} disabled={removing?.sending} onClick={() => setRemoving(null)}>
              Cancelar
            </Button>
            <Button variant="danger" loading={removing?.sending ?? false} onClick={() => removing && void confirmRemove(removing.skill)}>
              Remover
            </Button>
          </>
        }
      />
    </div>
  );
}

function SkillTags({ skill }: { skill: SkillSummary }) {
  return (
    <>
      {skill.enabled ? (
        <Badge tone="accent" icon={<PixelIcon name="star" />}>
          Ativa
        </Badge>
      ) : null}
      <Badge tone={skill.source === "sistema" ? "neutral" : "info"}>{skillOriginLabel(skill.source, skill.origin.kind)}</Badge>
      {skill.adult ? <Badge tone="danger">+18</Badge> : null}
    </>
  );
}

function SkillCard({
  ids,
  skill,
  busy,
  pending,
  onToggle,
  onDetail,
  onRemove,
}: {
  ids: string;
  skill: SkillSummary;
  busy: boolean;
  pending: boolean;
  onToggle: () => void;
  onDetail: () => void;
  onRemove: () => void;
}) {
  const nameId = `${ids}-s-${skill.id}`;
  const lic = skillLicense(skill.license, skill.license_source);
  return (
    <ListCard
      title={skill.name}
      titleId={nameId}
      selected={skill.enabled}
      tags={<SkillTags skill={skill} />}
      meta={lic ? `Licença: ${lic}` : <span className="mdl-note--warn">Sem licença informada</span>}
      actions={
        <>
          <Button
            size="sm"
            variant={skill.enabled ? "secondary" : "primary"}
            aria-describedby={nameId}
            loading={pending}
            disabled={busy}
            onClick={onToggle}
          >
            {skill.enabled ? "Desativar" : "Ativar"}
          </Button>
          <Button size="sm" aria-describedby={nameId} onClick={onDetail}>
            Ver detalhes
          </Button>
          {skill.source === "importada" ? (
            <Button size="sm" variant="danger" aria-describedby={nameId} disabled={busy} onClick={onRemove}>
              Remover
            </Button>
          ) : null}
        </>
      }
    >
      {skill.description ? <p className="mdl-note mdl-skill-desc">{skill.description}</p> : null}
    </ListCard>
  );
}

function SkillDetailBody({ skill }: { skill: SkillDetail }) {
  const lic = skillLicense(skill.license, skill.license_source);
  const origin = skill.origin;
  const originText =
    origin.kind === "caliope"
      ? `Caliope (${origin.repo ?? ""}, commit ${(origin.commit ?? "").slice(0, 7)})`
      : origin.kind === "github"
        ? `github.com/${origin.owner ?? ""}/${origin.repo ?? ""}${origin.path ? `/${origin.path}` : ""} · versão ${(origin.commit ?? "").slice(0, 7)}`
        : origin.kind === "pasta"
          ? `pasta ${origin.path ?? ""}`
          : "desconhecida";
  return (
    <div className="mdl-confirm">
      <div className="list-card__tags">
        <SkillTags skill={skill} />
      </div>
      <p>
        Licença: {lic ? <b>{lic}</b> : <b className="mdl-note--warn">sem licença informada</b>}
        {skill.version ? ` · versão ${skill.version}` : ""}
        {skill.author ? ` · autor: ${skill.author}` : ""}
      </p>
      <p className="mdl-note">
        Origem: <code className="path">{originText}</code>
      </p>
      {skill.description ? <p>{skill.description}</p> : null}
      {skill.warning ? <p className="callout callout--warn">{skill.warning}</p> : null}
      <h4 className="mdl-skill-sub">Conteúdo (SKILL.md)</h4>
      <pre className="mdl-skill-md" tabIndex={0} aria-label="Conteúdo do SKILL.md">
        {skill.skill_md}
      </pre>
      <h4 className="mdl-skill-sub">Arquivos</h4>
      <SkillFilesList files={skill.files} />
      {skill.files_truncated ? <p className="hint">A lista de arquivos foi cortada (pastas demais).</p> : null}
      {skill.removable ? null : <p className="hint">As skills do sistema não podem ser removidas, só desativadas.</p>}
      <p className="hint">{plural(skill.files.filter((f) => f.status === "ignorado").length, "arquivo ignorado", "arquivos ignorados")}: nunca são executados.</p>
    </div>
  );
}
