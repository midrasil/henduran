import { useId, useRef, useState, type RefObject } from "react";

import type { BackendInfo } from "../../api/backend";
import { FIT_LABEL, type EngineStatus, type LocalModel, type ModelFit, type ModelSuggestion, type ModelsResponse } from "../../api/engine";
import type { FolderPicker } from "../../api/folderPicker";
import { formatCount, licenseLabel, searchHub, type DownloadItem, type HubResult } from "../../api/hub";
import { Badge, Button, ListCard, PixelIcon } from "../../ui";
import { LibraryCard, type LibraryFilter } from "./LibraryCard";
import { IconButton, MenuAction, MenuButton, MenuCheck, MenuHeading, MenuRadio, SearchBox } from "./ListTools";
import { describe, displayName, normalizeSearch } from "./modelsText";
import { PcDialog } from "./PcDialog";
import { RepoDialog } from "./RepoDialog";

/** Filtro de capacidade da coluna da esquerda. */
export type CapacityFilter = "qualquer" | "esconder" | "placa";

export interface ModelsPaneProps {
  info: BackendInfo;
  models: ModelsResponse | null;
  modelsError: string | null;
  engine: EngineStatus | null;
  suggestions: ModelSuggestion[] | null;
  /** Id do modelo com uma ação em andamento (carregar, ocultar, descarregar). */
  pendingModel: string | null;
  onLoad: (model: LocalModel) => void;
  onUnload: () => void;
  onToggleHidden: (model: LocalModel) => void;
  onDelete: (model: LocalModel) => void;
  onEngineDownload: () => void;
  /** Muda quando um download termina, para atualizar "Você já tem" no repositório aberto. */
  refreshToken: number;
  downloads: DownloadItem[];
  downloadsError: string | null;
  onDownloadStarted: (item: DownloadItem) => void;
  onCancelDownload: (id: string) => Promise<void>;
  onRetryDownload: (id: string) => Promise<void>;
  onForgetDownload: (id: string) => Promise<void>;
  /** Pastas lidas mudaram (atualiza a lista de modelos). */
  onFoldersChanged: () => void;
  copyText: (text: string) => Promise<void>;
  pickFolder?: FolderPicker;
  /** Título "Downloads" (o foco volta para ele depois de apagar um modelo). */
  libraryHeadingRef?: RefObject<HTMLHeadingElement | null>;
}

type SearchState =
  | { kind: "idle" }
  | { kind: "loading"; query: string }
  | { kind: "done"; query: string; results: HubResult[] }
  | { kind: "error"; message: string };

const CAPACITY_LABEL: Record<CapacityFilter, string> = {
  qualquer: "Qualquer modelo",
  esconder: "Esconder os pesados demais para este PC",
  placa: "Só os que cabem na placa de vídeo",
};

/** Onde a sugestão roda, pelo que a lista informa (`gpu`); a lista só sugere o que cabe neste PC. */
const suggestionFit = (s: ModelSuggestion): ModelFit => (s.gpu ? "gpu" : "cpu_lento");

/** O filtro de capacidade só vale para o que tem estimativa; resultados da busca online não têm. */
function capacityOk(fit: ModelFit | null, cap: CapacityFilter): boolean {
  if (!fit || cap === "qualquer") return true;
  return cap === "esconder" ? fit !== "pesado_demais" : fit === "gpu";
}

/**
 * Aba **Modelos** (docs/ui-ux/14-modelos.md, seção 11): à esquerda, tudo o que ainda não foi baixado
 * (sugestões para este PC ou resultados da busca), numa lista única; à direita, o cartão Downloads
 * com o que está baixando e os modelos baixados.
 */
export function ModelsPane(props: ModelsPaneProps) {
  const { info, models, modelsError, engine, suggestions, downloads } = props;
  const ids = useId();
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState<SearchState>({ kind: "idle" });
  const [cap, setCap] = useState<CapacityFilter>("qualquer");
  const [showHidden, setShowHidden] = useState(false);
  const [libFilter, setLibFilter] = useState<LibraryFilter>("todos");
  const [repoId, setRepoId] = useState<string | null>(null);
  const [pcOpen, setPcOpen] = useState(false);
  const [welcomeDone, setWelcomeDone] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const pcButtonRef = useRef<HTMLElement | null>(null);

  const runSearch = async (text: string) => {
    const q = text.trim();
    setSearch({ kind: "loading", query: q });
    try {
      const { results } = await searchHub(info, q);
      setSearch({ kind: "done", query: q, results });
    } catch (error) {
      setSearch({ kind: "error", message: describe(error) });
    }
  };

  const searchTerm = (term: string) => {
    setQuery(term);
    void runSearch(term);
  };

  const openPc = () => {
    pcButtonRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setPcOpen(true);
  };

  if (modelsError && !models) {
    return <p className="text-danger">Não foi possível listar os modelos: {modelsError}</p>;
  }
  if (!models) return <p className="hint">Procurando modelos…</p>;

  const all = models.models;
  const hiddenCount = all.filter((m) => m.hidden).length;
  const showingHidden = showHidden && hiddenCount > 0;
  const activeFilters = (cap !== "qualquer" ? 1 : 0) + (showingHidden ? 1 : 0);

  const dialogs = (
    <>
      <RepoDialog
        info={info}
        repoId={repoId}
        refreshToken={props.refreshToken}
        onClose={() => setRepoId(null)}
        onShowLibrary={() => {
          setRepoId(null);
          setLibFilter("baixados");
        }}
        onDownloadStarted={(item) => {
          props.onDownloadStarted(item);
          setRepoId(null);
          setLibFilter((f) => (f === "baixados" ? "todos" : f));
        }}
        returnFocusRef={listRef}
      />
      <PcDialog
        open={pcOpen}
        info={info}
        onClose={() => setPcOpen(false)}
        onChange={props.onFoldersChanged}
        copyText={props.copyText}
        {...(props.pickFolder ? { pickFolder: props.pickFolder } : {})}
        returnFocusRef={pcButtonRef}
      />
    </>
  );

  /* ---------------------------------------------- tela inicial sem modelo */
  const welcome = !welcomeDone && all.length === 0 && downloads.length === 0 && search.kind === "idle" && !query;
  if (welcome) {
    const installed = engine?.installed ?? false;
    return (
      <>
        <div key="welcome" className="mdl-welcome surface-parchment">
          <h3 className="mdl-welcome__title">Vamos dar uma voz ao Narrador</h3>
          <p>Para jogar, o Henduran precisa de um modelo de IA que rode neste computador. São dois passos.</p>
          <ol className="mdl-steps">
            <li className={installed ? "mdl-steps__done" : ""}>
              <strong>1. Motor de IA</strong>
              <span>
                {installed ? (
                  <>
                    <PixelIcon name="check" /> Instalado.
                  </>
                ) : (
                  "Baixe o motor de IA (llama.cpp)."
                )}
              </span>
              {installed ? null : (
                <Button size="sm" variant="primary" onClick={props.onEngineDownload}>
                  Baixar o motor
                </Button>
              )}
            </li>
            <li>
              <strong>2. Um modelo</strong>
              <span>Escolha uma das sugestões para este PC, busque outro ou use modelos que você já tem.</span>
            </li>
          </ol>
          <WelcomeSuggestions ids={ids} suggestions={suggestions} onSearch={searchTerm} />
          <div className="actions">
            <Button
              onClick={() => {
                setWelcomeDone(true);
                requestAnimationFrame(() => document.getElementById(`${ids}-q`)?.focus());
              }}
            >
              Buscar modelos
            </Button>
            <Button onClick={openPc}>Já tenho modelos neste PC</Button>
          </div>
        </div>
        {dialogs}
      </>
    );
  }

  /* ------------------------------------------------- coluna da esquerda */
  const q = normalizeSearch(query);
  const results = search.kind === "done" ? search.results : null;
  /** Quantização local por repositório (`autor/repo/arquivo` na pasta do app). */
  const owned = new Map<string, string>();
  for (const m of all) {
    if (m.source === "extra") continue;
    const parts = m.id.split("/");
    if (parts.length >= 3) owned.set(`${parts[0]}/${parts[1]}`.toLowerCase(), m.quant ?? displayName(m.name));
  }
  // Sugestão que você já baixou (o termo de busca aparece no nome de um modelo seu) não volta à lista.
  const haveSuggestion = (s: ModelSuggestion) => {
    const term = normalizeSearch(s.search);
    return !!term && all.some((m) => normalizeSearch(`${m.id} ${m.name}`).includes(term));
  };
  const sugRows = (suggestions ?? []).filter(
    (s) => !haveSuggestion(s) && (!q || normalizeSearch(`${s.name} ${s.search}`).includes(q)) && capacityOk(suggestionFit(s), cap),
  );

  let listBody;
  if (results) {
    listBody = results.length ? (
      <ul className="mdl-wlist__items" aria-label="Resultados da busca">
        {results.map((r) => (
          <li key={r.id}>
            <ResultRow result={r} have={owned.get(r.id.toLowerCase()) ?? null} onOpen={() => setRepoId(r.id)} />
          </li>
        ))}
      </ul>
    ) : (
      <p className="hint mdl-wlist__empty">Nenhum modelo GGUF encontrado para “{search.kind === "done" ? search.query : ""}”.</p>
    );
  } else if (suggestions === null) {
    listBody = <p className="hint mdl-wlist__empty">Lendo as sugestões para este PC…</p>;
  } else if (sugRows.length) {
    listBody = (
      <ul className="mdl-wlist__items" aria-label="Sugestões para este PC">
        {sugRows.map((s) => (
          <li key={`${s.search}-${s.quant}`}>
            <SuggestionRow suggestion={s} onSearch={() => searchTerm(s.search)} />
          </li>
        ))}
      </ul>
    );
  } else {
    listBody = (
      <p className="hint mdl-wlist__empty">
        {q ? `Nada combina com “${query.trim()}”.` : cap !== "qualquer" ? "Nada com este filtro." : "Nenhuma sugestão nova para este PC. Use Buscar online."}
      </p>
    );
  }

  return (
    <>
      <div key="split" className="mdl-split">
        <aside className="mdl-side" aria-label="Modelos para baixar">
          <div className="mdl-sline" role="search">
            <SearchBox
              id={`${ids}-q`}
              label="Buscar modelos"
              value={query}
              placeholder="Buscar modelos…"
              onChange={setQuery}
              onSubmit={() => void runSearch(query)}
              onClear={() => setSearch({ kind: "idle" })}
            />
            <MenuButton
              label="Filtros"
              icon="filter"
              badge={activeFilters}
              badgeText={activeFilters === 1 ? "1 filtro ativo" : `${activeFilters} filtros ativos`}
              menuLabel="Filtros"
            >
              {(close) => (
                <>
                  <MenuHeading>Capacidade deste PC</MenuHeading>
                  {(Object.keys(CAPACITY_LABEL) as CapacityFilter[]).map((key) => (
                    <MenuRadio key={key} checked={cap === key} onSelect={() => setCap(key)}>
                      {CAPACITY_LABEL[key]}
                    </MenuRadio>
                  ))}
                  {hiddenCount ? (
                    <>
                      <MenuHeading>Downloads</MenuHeading>
                      <MenuCheck checked={showHidden} onToggle={() => setShowHidden((v) => !v)}>
                        Mostrar modelos ocultos ({hiddenCount})
                      </MenuCheck>
                    </>
                  ) : null}
                  <MenuAction
                    disabled={activeFilters === 0}
                    onSelect={() => {
                      setCap("qualquer");
                      setShowHidden(false);
                      close();
                    }}
                  >
                    Limpar filtros
                  </MenuAction>
                </>
              )}
            </MenuButton>
            <IconButton
              label="Buscar online"
              tip="Buscar online (Hugging Face; só repositórios públicos com .gguf)"
              icon="globe"
              variant="primary"
              loading={search.kind === "loading"}
              onClick={() => void runSearch(query)}
            />
          </div>

          <p className="visually-hidden" aria-live="polite" data-testid="search-status">
            {search.kind === "loading"
              ? "Buscando…"
              : search.kind === "done"
                ? search.results.length === 0
                  ? `Nenhum modelo GGUF encontrado para "${search.query}".`
                  : `${search.results.length} repositório(s) encontrado(s).`
                : ""}
          </p>
          {search.kind === "error" ? (
            <p className="callout callout--danger" role="alert">
              Não foi possível buscar: {search.message}
            </p>
          ) : null}

          <div className="mdl-wlist" ref={listRef} tabIndex={-1}>
            {listBody}
          </div>
          <p className="mdl-side__foot">{results ? "Resultados da busca." : "Sugestões para este PC."} Nada é baixado sozinho.</p>
        </aside>

        <LibraryCard
          models={all}
          selectedId={models.active}
          engine={engine}
          downloads={downloads}
          downloadsError={props.downloadsError}
          filter={libFilter}
          onFilter={setLibFilter}
          showHidden={showingHidden}
          pendingModel={props.pendingModel}
          onLoad={props.onLoad}
          onUnload={props.onUnload}
          onToggleHidden={props.onToggleHidden}
          onDelete={props.onDelete}
          onCancel={props.onCancelDownload}
          onRetry={props.onRetryDownload}
          onForget={props.onForgetDownload}
          onOpenPc={openPc}
          {...(props.libraryHeadingRef ? { headingRef: props.libraryHeadingRef } : {})}
        />
      </div>
      {dialogs}
    </>
  );
}

/* ------------------------------------------------------------ linhas */

function SuggestionRow({ suggestion: s, onSearch }: { suggestion: ModelSuggestion; onSearch: () => void }) {
  const fit = suggestionFit(s);
  return (
    <button type="button" className="mdl-wi" title={`${s.name}. Buscar este modelo no Hugging Face. ${s.why}`} onClick={onSearch}>
      <b>{s.name}</b>
      <span>
        {s.quant} · {FIT_LABEL[fit]}
      </span>
      <span className="visually-hidden">. {s.why} Buscar este modelo.</span>
    </button>
  );
}

function ResultRow({ result: r, have, onOpen }: { result: HubResult; have: string | null; onOpen: () => void }) {
  return (
    <button type="button" className="mdl-wi" title={`${r.id}. Ver os arquivos deste repositório`} onClick={onOpen}>
      <b>{r.id}</b>
      <span>
        {formatCount(r.downloads)} downloads · {r.license ? licenseLabel(r.license) : "sem licença informada"}
      </span>
      {have || r.restricted || !r.license ? (
        <span className="mdl-wi__marks">
          {have ? <i className="mdl-mk mdl-mk--on">Você tem: {have}</i> : null}
          {r.restricted ? <i className="mdl-mk mdl-mk--warn">Restrito</i> : null}
          {!r.license ? (
            <i className="mdl-mk mdl-mk--warn" title="Sem licença informada: confira antes de usar" aria-hidden="true">
              !
            </i>
          ) : null}
        </span>
      ) : null}
    </button>
  );
}

function WelcomeSuggestions({ ids, suggestions, onSearch }: { ids: string; suggestions: ModelSuggestion[] | null; onSearch: (term: string) => void }) {
  if (suggestions === null) return <p className="hint">Lendo as sugestões para este PC…</p>;
  return (
    <>
      <ul className="mdl-sugs" aria-label="Sugestões para este PC">
        {suggestions.map((s, index) => {
          const titleId = `${ids}-s-${index}`;
          return (
            <ListCard
              key={`${s.search}-${s.quant}`}
              title={s.name}
              titleId={titleId}
              tags={<Badge tone={s.gpu ? "success" : "warn"}>{FIT_LABEL[suggestionFit(s)]}</Badge>}
              meta={<>{s.quant}</>}
              actions={
                <Button size="sm" aria-describedby={titleId} onClick={() => onSearch(s.search)}>
                  Buscar este modelo
                </Button>
              }
            >
              <p className="mdl-note mdl-note--why">{s.why}</p>
              <p className="mdl-note">Licença: {s.license ?? "a lista não informa; confira no repositório antes de baixar."}</p>
            </ListCard>
          );
        })}
      </ul>
      <p className="hint">
        Sugestões baseadas na sua placa e na memória, vindas da lista do Caliope. São só sugestões: nada é escolhido
        nem baixado sozinho.
      </p>
    </>
  );
}
