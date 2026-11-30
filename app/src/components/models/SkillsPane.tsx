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
import { Badge, Button, Dialog, ListCard, PixelIcon } from "../../ui";
import { MenuAction, MenuButton, MenuCheck, MenuHeading, SearchBox } from "./ListTools";
import { SkillFilesList, SkillImportDialog, type SkillImportRequest } from "./SkillImportDialog";
import {
  describe,
  matchesWords,
  plural,
  SKILLS_LICENSE_NOTE,
  SKILLS_NOTE,
  skillLicense,
  skillOriginLabel,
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
 * Aba **Skills** (docs/ui-ux/14-modelos.md, seção 11): à esquerda, o acervo do sistema que ainda não
 * está ativo (uma linha por skill, com busca, filtros e o + de Adicionar skill); à direita, o cartão
 * **Skills ativas e importadas**. Ativar/Desativar define só a **disponibilidade** (cada Cena usa até
 * 3; a escolha por Cena virá na tela da Jornada). Scripts nunca são executados.
 */
export function SkillsPane({ info, skills, error, onReload, copyText, pickFolder = defaultPickFolder }: SkillsPaneProps) {
  const ids = useId();
  const [query, setQuery] = useState("");
  const [hideAdult, setHideAdult] = useState(false);
  const [hideNoLicense, setHideNoLicense] = useState(false);
  const [shown, setShown] = useState(SKILLS_PAGE);
  const [pending, setPending] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [importing, setImporting] = useState<SkillImportRequest | null>(null);
  const [detail, setDetail] = useState<DetailState | null>(null);
  const [removing, setRemoving] = useState<{ skill: SkillSummary; sending: boolean } | null>(null);
  const addFocus = useRef<HTMLElement | null>(null);
  const mineHeading = useRef<HTMLHeadingElement>(null);
  const cancelRemoveRef = useRef<HTMLButtonElement>(null);

  useEffect(() => setShown(SKILLS_PAGE), [query, hideAdult, hideNoLicense]);

  if (error && !skills) return <p className="text-danger">Não foi possível listar as skills: {error}</p>;
  if (!skills) return <p className="hint">Carregando as skills…</p>;

  const all = skills.skills;
  const max = skills.max_active;
  const active = all.filter((s) => s.enabled).length;
  const mine = all.filter((s) => s.enabled || s.source === "importada");
  const library = all.filter(
    (s) =>
      s.source === "sistema" &&
      !s.enabled &&
      !(hideAdult && s.adult) &&
      !(hideNoLicense && !s.license) &&
      (!query.trim() || matchesWords(`${s.name} ${s.folder} ${s.description} ${s.tags.join(" ")}`, query)),
  );
  const visible = library.slice(0, shown);
  const activeFilters = (hideAdult ? 1 : 0) + (hideNoLicense ? 1 : 0);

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
      requestAnimationFrame(() => mineHeading.current?.focus());
    } catch (err) {
      setActionError(describe(err));
    } finally {
      setRemoving(null);
    }
  };

  const startImport = async (mode: "github" | "pasta") => {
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

  /** Guarda o botão + para o foco voltar a ele quando a importação fechar. */
  const rememberAdd = () => {
    addFocus.current = document.activeElement?.closest(".mdl-menu-wrap")?.querySelector<HTMLElement>("button") ?? null;
  };

  const detailSkill = detail?.kind === "done" ? detail.skill : null;

  return (
    <div className="mdl-split">
      <aside className="mdl-side" aria-label="Acervo de skills">
        <div className="mdl-sline" role="search">
          <SearchBox id={`${ids}-q`} label="Buscar skills" value={query} placeholder="Buscar skills…" onChange={setQuery} />
          <MenuButton
            label="Filtros"
            icon="filter"
            badge={activeFilters}
            badgeText={activeFilters === 1 ? "1 filtro ativo" : `${activeFilters} filtros ativos`}
            menuLabel="Filtros"
          >
            {(close) => (
              <>
                <MenuHeading>Conteúdo</MenuHeading>
                <MenuCheck checked={hideAdult} onToggle={() => setHideAdult((v) => !v)}>
                  Ocultar conteúdo adulto (+18)
                </MenuCheck>
                <MenuHeading>Licença</MenuHeading>
                <MenuCheck checked={hideNoLicense} onToggle={() => setHideNoLicense((v) => !v)}>
                  Esconder as sem licença informada
                </MenuCheck>
                <MenuAction
                  disabled={activeFilters === 0}
                  onSelect={() => {
                    setHideAdult(false);
                    setHideNoLicense(false);
                    close();
                  }}
                >
                  Limpar filtros
                </MenuAction>
              </>
            )}
          </MenuButton>
          <MenuButton label="Adicionar skill" icon="plus" variant="primary" menuLabel="Adicionar skill">
            {(close) => (
              <>
                <MenuAction
                  onSelect={() => {
                    rememberAdd();
                    close();
                    void startImport("github");
                  }}
                >
                  Importar do skills.sh ou do GitHub…
                </MenuAction>
                <MenuAction
                  onSelect={() => {
                    rememberAdd();
                    close();
                    void startImport("pasta");
                  }}
                >
                  Importar de uma pasta…
                </MenuAction>
              </>
            )}
          </MenuButton>
        </div>

        <div className="mdl-wlist" tabIndex={-1}>
          {visible.length ? (
            <ul className="mdl-wlist__items" aria-label="Skills do acervo">
              {visible.map((s) => (
                <li key={s.id}>
                  <button type="button" className="mdl-wi mdl-wi--line" title={s.description || s.name} onClick={() => void openDetail(s.id)}>
                    <b>{s.name}</b>
                    {s.adult || !s.license ? (
                      <span className="mdl-wi__marks">
                        {s.adult ? <i className="mdl-mk mdl-mk--bad">+18</i> : null}
                        {!s.license ? (
                          <i className="mdl-mk mdl-mk--warn" title="Sem licença informada">
                            !<span className="visually-hidden"> Sem licença informada</span>
                          </i>
                        ) : null}
                      </span>
                    ) : null}
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="hint mdl-wlist__empty">{query.trim() ? `Nada combina com “${query.trim()}”.` : "Nada com este filtro."}</p>
          )}
          {library.length > visible.length ? (
            <div className="actions">
              <Button size="sm" onClick={() => setShown((n) => n + SKILLS_PAGE)}>
                Mostrar mais {Math.min(SKILLS_PAGE, library.length - visible.length)}
              </Button>
            </div>
          ) : null}
        </div>
        <p className="mdl-side__foot" title={SKILLS_NOTE}>
          Acervo do sistema: mostrando {visible.length.toLocaleString("pt-BR")} de {library.length.toLocaleString("pt-BR")}. Clique numa
          skill para ver e ativar.
        </p>
      </aside>

      <section className="mdl-lib surface-parchment" aria-labelledby={`${ids}-mine`}>
        <div className="mdl-lib__head">
          <h3 id={`${ids}-mine`} ref={mineHeading} tabIndex={-1} className="mdl-lib__title">
            Skills ativas e importadas
          </h3>
          <p className="mdl-lib__meta" title={`${SKILLS_NOTE} ${SKILLS_LICENSE_NOTE}`}>
            {active} de {max} ativas · até {max} por Cena · scripts nunca são executados
          </p>
        </div>
        <div className="mdl-lib__body">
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
          {mine.length ? (
            <ul className="card-list" aria-label="Skills ativas e importadas">
              {mine.map((s) => (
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
            <p className="hint mdl-lib__empty">Nenhuma skill ativa nem importada. Escolha uma no acervo, à esquerda, ou use Adicionar skill.</p>
          )}
        </div>
      </section>

      <SkillImportDialog
        info={info}
        request={importing}
        onClose={() => setImporting(null)}
        copyText={copyText}
        returnFocusRef={addFocus}
        onImported={(skill) => {
          setImporting(null);
          setNotice(`${skill.name} importada. Ela está desativada: ative quando quiser.`);
          void onReload();
        }}
      />

      <Dialog
        open={detail !== null}
        size="wide"
        title={detailSkill ? detailSkill.name : "Detalhes da skill"}
        onClose={() => setDetail(null)}
        returnFocusRef={mineHeading}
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
        returnFocusRef={mineHeading}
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

/** Etiquetas da skill (como no protótipo): Ativa, origem, licença (ou "Sem licença informada") e +18. */
function SkillTags({ skill, license = false }: { skill: SkillSummary; license?: boolean }) {
  const lic = skillLicense(skill.license, skill.license_source);
  return (
    <>
      {skill.enabled ? (
        <Badge tone="info" icon={<PixelIcon name="star" />}>
          Ativa
        </Badge>
      ) : null}
      <Badge tone={skill.source === "sistema" ? "neutral" : "accent"}>{skillOriginLabel(skill.source, skill.origin.kind)}</Badge>
      {license ? (
        lic ? (
          <Badge>
            <span className="visually-hidden">Licença: </span>
            {lic}
          </Badge>
        ) : (
          <Badge tone="warn">Sem licença informada</Badge>
        )
      ) : null}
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
  return (
    <ListCard
      title={skill.name}
      titleId={nameId}
      selected={skill.enabled}
      tags={<SkillTags skill={skill} license />}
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
      {skill.description ? (
        <p className="mdl-note mdl-skill-desc" title={skill.description}>
          {skill.description}
        </p>
      ) : null}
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
      <div className="list-card__tags mdl-tags">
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
