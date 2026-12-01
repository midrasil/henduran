import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import type { BackendInfo } from "../../api/backend";
import {
  createNote,
  deleteNote,
  fetchKnowledge,
  fetchNotes,
  fetchNpc,
  fetchNpcs,
  openDiary,
  peekNpc,
  updateNote,
  type DiaryNote,
  type KnowledgeGroup,
  type NpcBlock,
  type NpcCard,
  type NpcSheet,
} from "../../api/diary";
import { describeError } from "../../lib/format";
import { Button, Dialog, PixelIcon, TabPanel, Tabs, tabId, type PixelIconName } from "../../ui";
import { DiaryContext, type DiaryContextValue, type NotesApi } from "./diary/DiaryContext";
import { searchDiary } from "./diary/diarySearch";
import {
  BLOCK_WHAT,
  capitalize,
  makeNamer,
  plural,
  type DiaryTab,
  type GroupBy,
  type OriginFilter,
  type PeopleFilter,
} from "./diary/diaryText";
import { KnowledgeView } from "./diary/KnowledgeView";
import { NotesView } from "./diary/NotesView";
import { NpcSheetView, SHEET_HEADING_ID } from "./diary/NpcSheetView";
import { DjButton, LoadError, Loading } from "./diary/parts";
import { FILTER_LABEL, passes, PeopleView } from "./diary/PeopleView";
import { SearchView } from "./diary/SearchView";
import "./DiaryDialog.css";

export type { DiaryTab } from "./diary/diaryText";

/** De onde o Diário abre: numa aba, ou já na ficha de um NPC (em Conhecidos). Sem destino, na última aba. */
export type DiaryTarget = { tab: DiaryTab } | { npcId: number };

const PREFIX = "diario";
const TABS: { id: DiaryTab; label: string; icon: PixelIconName }[] = [
  { id: "sei", label: "O que sei", icon: "scroll" },
  { id: "npcs", label: "Conhecidos", icon: "tab-description" },
  { id: "notas", label: "Anotações", icon: "quill" },
];
const ACTIVE_TAB = `.diary [role="tab"][aria-selected="true"]`;
const NARROW = "(max-width: 900px)";

function useMediaQuery(query: string): boolean {
  const get = () => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia(query).matches;
  const [match, setMatch] = useState(get);
  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const list = window.matchMedia(query);
    const on = () => setMatch(list.matches);
    on();
    list.addEventListener?.("change", on);
    return () => list.removeEventListener?.("change", on);
  }, [query]);
  return match;
}

export interface DiaryDialogProps {
  open: boolean;
  onClose: () => void;
  info: BackendInfo;
  characterName: string;
  /** Onde abrir (o rótulo de quem fala e "ver no diário" abrem a ficha do NPC). */
  target?: DiaryTarget | null;
  /** Há uma Cena aberta (o texto do filtro "Nesta Cena" vazio muda Fora de Cena). */
  inScene?: boolean;
  /** Títulos das Cenas por id, para "Cena 3, A carta da garça". */
  sceneTitles?: ReadonlyMap<number, string>;
}

const NO_TITLES: ReadonlyMap<number, string> = new Map();

/**
 * Diário (09-tela-da-jornada.md, item 2.9; protótipo `docs/ui-ux/prototipos/diario.html`): trilho com a
 * busca e as abas O que sei, Conhecidos e Anotações; conteúdo em pergaminho. Lê o banco pelo serviço
 * (funciona sem modelo); só as anotações são escritas pelo jogador. Cada abertura registra a marca
 * "novo" (`diary/open`) e relê os dados. O Esc anda em camadas: popup, edição ou confirmação, busca
 * com foco, ficha → lista (ou resultados) e só então fecha.
 */
export function DiaryDialog({ open, onClose, info, characterName, target = null, inScene = false, sceneTitles = NO_TITLES }: DiaryDialogProps) {
  const [tab, setTab] = useState<DiaryTab>("sei");
  const [query, setQuery] = useState("");
  const [backQuery, setBackQuery] = useState<string | null>(null);
  const [sheetId, setSheetId] = useState<number | null>(null);
  const [filter, setFilter] = useState<PeopleFilter>("todos");
  const [group, setGroup] = useState<GroupBy>("assunto");
  const [origin, setOrigin] = useState<OriginFilter>("todas");

  const [knowledge, setKnowledge] = useState<KnowledgeGroup[] | null>(null);
  const [knowledgeError, setKnowledgeError] = useState<string | null>(null);
  const [cards, setCards] = useState<NpcCard[] | null>(null);
  const [cardsError, setCardsError] = useState<string | null>(null);
  const [notes, setNotes] = useState<DiaryNote[] | null>(null);
  const [notesError, setNotesError] = useState<string | null>(null);
  const [since, setSince] = useState<string | null | undefined>(undefined);
  const [sheets, setSheets] = useState<Record<number, NpcSheet>>({});
  const [sheetError, setSheetError] = useState<{ id: number; message: string } | null>(null);

  const [editing, setEditing] = useState<number | null>(null);
  const [confirming, setConfirming] = useState<number | null>(null);
  const [noteBusy, setNoteBusy] = useState(false);
  const [noteError, setNoteError] = useState<string | null>(null);
  const [asking, setAsking] = useState<NpcBlock | null>(null);
  const [peekBusy, setPeekBusy] = useState(false);
  const [peekError, setPeekError] = useState<string | null>(null);
  const [live, setLive] = useState({ text: "", n: 0 });
  const [, setFocusTick] = useState(0);

  const narrow = useMediaQuery(NARROW);
  const mainRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const focusReq = useRef<string[] | null>(null);
  const scrollReq = useRef<number | null>(null);
  const scrollIntoReq = useRef<string | null>(null);
  const listTop = useRef(0);
  const searchTop = useRef(0);
  const returnSel = useRef<string | null>(null);
  const requested = useRef(new Set<number>());
  const announceNames = useRef(false);

  const announce = useCallback((text: string) => setLive((p) => ({ text, n: p.n + 1 })), []);
  /** Pede o foco num destes seletores (o primeiro que existir), assim que ele aparecer. */
  const requestFocus = useCallback((...selectors: string[]) => {
    focusReq.current = selectors;
    setFocusTick((n) => n + 1);
  }, []);

  /* ------------------------------------------------------------ leitura */
  const loadKnowledge = useCallback(async () => {
    setKnowledgeError(null);
    try {
      setKnowledge((await fetchKnowledge(info)).subjects);
    } catch (e) {
      setKnowledgeError(describeError(e));
    }
  }, [info]);
  const loadCards = useCallback(async () => {
    setCardsError(null);
    try {
      setCards((await fetchNpcs(info, "todos")).npcs);
    } catch (e) {
      setCardsError(describeError(e));
    }
  }, [info]);
  const loadNotes = useCallback(async () => {
    setNotesError(null);
    try {
      setNotes((await fetchNotes(info)).notes);
    } catch (e) {
      setNotesError(describeError(e));
    }
  }, [info]);
  const loadSheet = useCallback(
    async (id: number) => {
      setSheetError(null);
      try {
        const { npc } = await fetchNpc(info, id);
        setSheets((s) => ({ ...s, [id]: npc }));
      } catch (e) {
        setSheetError({ id, message: describeError(e) });
      }
    },
    [info],
  );

  // Cada abertura: aplica o destino, registra a marca "novo" (antes de ler, para que "novo" seja o que
  // entrou desde a abertura anterior) e relê tudo.
  useEffect(() => {
    if (!open) {
      setEditing(null);
      setConfirming(null);
      setAsking(null);
      setQuery("");
      focusReq.current = null;
      return;
    }
    let active = true;
    if (target && "npcId" in target) {
      setTab("npcs");
      setSheetId(target.npcId);
      setBackQuery(null);
      setFilter("todos");
      returnSel.current = null;
      requestFocus(`#${SHEET_HEADING_ID}`);
    } else {
      if (target) {
        setTab(target.tab);
        setSheetId(null);
      }
      requestFocus(ACTIVE_TAB);
    }
    setQuery("");
    setSheets({});
    setSheetError(null);
    setKnowledge(null);
    setCards(null);
    setNotes(null);
    setSince(undefined);
    setPeekError(null);
    setNoteError(null);
    requested.current = new Set();
    announceNames.current = true;
    void (async () => {
      let mark: string | null | undefined;
      try {
        mark = (await openDiary(info)).since;
      } catch {
        mark = undefined; // sem a marca "novo" dos blocos; o resto do Diário funciona
      }
      if (!active) return;
      setSince(mark);
      await Promise.all([loadKnowledge(), loadCards(), loadNotes()]);
    })();
    return () => {
      active = false;
    };
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  // A ficha aberta é lida ao abrir (e de novo a cada abertura do Diário).
  useEffect(() => {
    if (open && sheetId !== null && cards !== null && !sheets[sheetId] && sheetError?.id !== sheetId) void loadSheet(sheetId);
  }, [open, sheetId, cards, sheets, sheetError, loadSheet]);

  const searching = query.trim() !== "";
  // A busca olha também o que é visível nas fichas: lê as fichas que faltam, uma vez por abertura.
  useEffect(() => {
    if (!open || !searching || !cards) return;
    for (const c of cards) {
      if (requested.current.has(c.id)) continue;
      requested.current.add(c.id);
      fetchNpc(info, c.id)
        .then((r) => setSheets((s) => (s[c.id] ? s : { ...s, [c.id]: r.npc })))
        .catch(() => undefined);
    }
  }, [open, searching, cards, info]);

  // A linha de quem está nesta Cena mostra onde a pessoa está (do Estado da Cena, na ficha): lê essas fichas.
  useEffect(() => {
    if (!open || !cards) return;
    for (const c of cards) {
      if (!c.in_scene || requested.current.has(c.id)) continue;
      requested.current.add(c.id);
      fetchNpc(info, c.id)
        .then((r) => setSheets((s) => (s[c.id] ? s : { ...s, [c.id]: r.npc })))
        .catch(() => undefined);
    }
  }, [open, cards, info]);

  const namer = useMemo(() => makeNamer(cards ?? []), [cards]);

  // Descoberta de nome desde a última abertura: anunciada uma vez, ao carregar.
  useEffect(() => {
    if (!cards || !announceNames.current) return;
    announceNames.current = false;
    const fresh = cards.filter((c) => c.name_new && namer.known(c));
    if (!fresh.length) return;
    const list = fresh.map((c) => `${namer.label(c)} (${c.article} ${(c.alias ?? "desconhecido").toLowerCase()})`).join(", ");
    announce(`${characterName} descobriu ${fresh.length === 1 ? "um nome" : `${fresh.length} nomes`}: ${list}.`);
  }, [cards, namer, announce, characterName]);

  const results = useMemo(
    () => (searching && cards && knowledge && notes ? searchDiary(query, { cards, sheets, knowledge, notes, namer }) : null),
    [searching, query, cards, sheets, knowledge, notes, namer],
  );
  const total = results?.total;
  useEffect(() => {
    if (!searching || total === undefined) return;
    const t = setTimeout(() => announce(total ? plural(total, "resultado", "resultados") : "Nenhum resultado"), 450);
    return () => clearTimeout(t);
  }, [query, searching, total, announce]);

  // Foco e rolagem pedidos: aplicados quando o elemento existe (a ficha pode chegar depois).
  useEffect(() => {
    const main = mainRef.current;
    const selectors = focusReq.current;
    if (selectors) {
      const el = selectors.map((s) => document.querySelector<HTMLElement>(s)).find(Boolean);
      if (el) {
        if (main && scrollReq.current !== null) main.scrollTop = scrollReq.current;
        scrollReq.current = null;
        focusReq.current = null;
        el.focus({ preventScroll: true });
        el.scrollIntoView?.({ block: "nearest" });
      }
    } else if (main && scrollReq.current !== null) {
      main.scrollTop = scrollReq.current;
      scrollReq.current = null;
    }
    if (scrollIntoReq.current) {
      const g = document.querySelector<HTMLElement>(scrollIntoReq.current);
      if (g) {
        g.scrollIntoView?.({ block: "start" });
        scrollIntoReq.current = null;
      }
    }
  });

  /* ------------------------------------------------------------ navegação */
  const changeTab = (id: DiaryTab) => {
    setQuery("");
    setBackQuery(null);
    setTab(id);
    setSheetId(null);
    setEditing(null);
    setConfirming(null);
    returnSel.current = null;
    scrollReq.current = 0;
  };

  const openNpc = useCallback(
    (id: number, returnTo?: string) => {
      const main = mainRef.current;
      if (query.trim()) {
        setBackQuery(query);
        searchTop.current = main?.scrollTop ?? 0;
        returnSel.current = returnTo ?? null;
        setQuery("");
      } else {
        setBackQuery(null);
        if (tab === "npcs" && sheetId === null) {
          listTop.current = main?.scrollTop ?? 0;
          returnSel.current = returnTo ?? null;
        } else {
          listTop.current = 0;
          returnSel.current = null;
        }
      }
      const card = cards?.find((c) => c.id === id);
      setFilter((f) => (card && !passes(f, card) ? "todos" : f));
      setTab("npcs");
      setSheetId(id);
      setEditing(null);
      setConfirming(null);
      scrollReq.current = 0;
      requestFocus(`#${SHEET_HEADING_ID}`);
    },
    [query, tab, sheetId, cards, requestFocus],
  );

  const backToList = () => {
    const id = sheetId;
    setSheetId(null);
    setEditing(null);
    setConfirming(null);
    const fallback = `[data-npc-row="${id}"]`;
    const sel = returnSel.current;
    returnSel.current = null;
    if (backQuery !== null) {
      setQuery(backQuery);
      setBackQuery(null);
      scrollReq.current = searchTop.current;
      announce("Resultados da busca");
    } else {
      scrollReq.current = listTop.current;
      announce("Lista de Conhecidos");
    }
    requestFocus(...(sel ? [sel, fallback] : [fallback]), ACTIVE_TAB);
  };

  const onFilter = (f: PeopleFilter) => {
    setFilter(f);
    const n = (cards ?? []).filter((c) => passes(f, c)).length;
    announce(n ? plural(n, "NPC", "NPCs") : "Ninguém neste filtro");
  };

  const onOrigin = (o: OriginFilter) => {
    const had = origin;
    setOrigin(o);
    const n = (knowledge ?? []).flatMap((g) => g.items).filter((k) => o === "todas" || k.origin === o).length;
    announce(plural(n, "registro", "registros"));
    if (had !== "todas" && o === "todas") requestFocus(`[data-seg="origin-todas"]`);
  };

  const seeAll = () => {
    const id = sheetId;
    const card = cards?.find((c) => c.id === id);
    setTab("sei");
    setGroup("pessoa");
    setOrigin("todas");
    setSheetId(null);
    scrollIntoReq.current = `[data-group="p-${id}"]`;
    requestFocus(`#${tabId(PREFIX, "sei")}`);
    if (card) announce(`O que sei, agrupado por pessoa, em ${namer.a11y(card)}`);
  };

  const clearSearch = () => {
    setQuery("");
    announce("Busca limpa");
    requestFocus("#diario-busca");
  };

  /* ------------------------------------------------------------ anotações */
  const noteRun = async (work: () => Promise<unknown>) => {
    setNoteBusy(true);
    setNoteError(null);
    try {
      await work();
      await loadNotes();
      return true;
    } catch (e) {
      setNoteError(describeError(e));
      return false;
    } finally {
      setNoteBusy(false);
    }
  };
  const notesApi: NotesApi = {
    editing,
    confirming,
    busy: noteBusy,
    error: noteError,
    startEdit: (id) => {
      setEditing(id);
      setConfirming(null);
      requestFocus(`[data-note-edit="${id}"]`);
    },
    cancelEdit: () => {
      const id = editing;
      setEditing(null);
      if (id !== null) requestFocus(`[data-note-editbtn="${id}"]`);
    },
    save: async (id, text) => {
      const ok = await noteRun(() => updateNote(info, id, text));
      if (ok) {
        setEditing(null);
        announce("Anotação salva");
        requestFocus(`[data-note-editbtn="${id}"]`);
      }
      return ok;
    },
    askDelete: (id) => {
      setConfirming(id);
      setEditing(null);
      requestFocus(`[data-note-cancel="${id}"]`);
    },
    cancelDelete: () => {
      const id = confirming;
      setConfirming(null);
      if (id !== null) requestFocus(`[data-note-delbtn="${id}"]`);
    },
    remove: async (id) => {
      const ok = await noteRun(() => deleteNote(info, id));
      setConfirming(null);
      if (ok) {
        announce("Anotação apagada");
        requestFocus("#diario-nova-nota", `#${SHEET_HEADING_ID}`, "#diario-busca");
      }
    },
    create: async (text, npcId) => {
      const ok = await noteRun(() => createNote(info, text, npcId));
      if (ok) announce("Anotação salva");
      return ok;
    },
  };

  /* ------------------------------------------------------------ espiar */
  const sheet = sheetId !== null ? sheets[sheetId] : undefined;
  const peek = async (block: NpcBlock, peeked: boolean) => {
    if (!sheet) return;
    setPeekBusy(true);
    setPeekError(null);
    try {
      const { npc } = await peekNpc(info, sheet.id, block, peeked);
      setSheets((s) => ({ ...s, [npc.id]: npc }));
      announce(peeked ? `${capitalize(BLOCK_WHAT[block])} aparece agora, marcado como spoiler.` : "Escondido de novo");
    } catch (e) {
      setPeekError(describeError(e));
    } finally {
      setPeekBusy(false);
    }
  };

  /* ------------------------------------------------------------ Esc em camadas */
  const onEscape = () => {
    if (editing !== null) return notesApi.cancelEdit();
    if (confirming !== null) return notesApi.cancelDelete();
    if (document.activeElement === searchRef.current && query) {
      setQuery("");
      announce("Busca limpa");
      return;
    }
    if (tab === "npcs" && sheetId !== null && !searching) return backToList();
    onClose();
  };

  const context: DiaryContextValue = {
    characterName,
    namer,
    titles: sceneTitles,
    query: searching ? query : "",
    since,
    cards: cards ?? [],
    sheets,
    openNpc,
    announce,
    notes: notesApi,
  };

  const counts: Record<DiaryTab, number | undefined> = {
    sei: knowledge ? knowledge.reduce((n, g) => n + g.items.length, 0) : undefined,
    npcs: cards ? cards.length : undefined,
    notas: notes ? notes.length : undefined,
  };

  const tabContent = (id: DiaryTab) => {
    if (id === "sei") {
      if (knowledgeError) return <LoadError what="o que você sabe" error={knowledgeError} onRetry={() => void loadKnowledge()} />;
      if (!knowledge) return <Loading />;
      return <KnowledgeView subjects={knowledge} group={group} origin={origin} onGroup={setGroup} onOrigin={onOrigin} />;
    }
    if (id === "notas") {
      if (notesError) return <LoadError what="as anotações" error={notesError} onRetry={() => void loadNotes()} />;
      if (!notes) return <Loading />;
      return <NotesView notes={notes} />;
    }
    if (cardsError) return <LoadError what="os Conhecidos" error={cardsError} onRetry={() => void loadCards()} />;
    if (!cards) return <Loading />;
    if (sheetId === null) return <PeopleView cards={cards} knowledge={knowledge} filter={filter} onFilter={onFilter} inScene={inScene} />;
    return (
      <>
        <nav className="dj-crumb" aria-label="Navegação da ficha">
          <DjButton onClick={backToList}>
            <PixelIcon name="chevron-left" /> {backQuery !== null ? `Voltar aos resultados de “${backQuery.trim()}”` : "Voltar à lista"}
          </DjButton>
          <span className="dj-cnt">
            Conhecidos{backQuery === null && filter !== "todos" ? ` · ${FILTER_LABEL[filter]}` : ""}
          </span>
        </nav>
        {sheetError && sheetError.id === sheetId ? (
          <LoadError what="a ficha" error={sheetError.message} onRetry={() => void loadSheet(sheetId)} />
        ) : !sheet ? (
          <Loading />
        ) : (
          <article className="dj-dos" aria-labelledby={SHEET_HEADING_ID}>
            <NpcSheetView
              sheet={sheet}
              notes={notes ?? []}
              onAskPeek={setAsking}
              onHide={(b) => void peek(b, false)}
              peekBusy={peekBusy}
              peekError={peekError}
              onSeeAll={seeAll}
            />
          </article>
        )}
      </>
    );
  };

  return (
    <DiaryContext.Provider value={context}>
      <Dialog
        open={open}
        onClose={onEscape}
        title={`Diário de ${characterName}`}
        titleExtra={
          <button type="button" className="dj-x tip-below tip-end" aria-label="Fechar o diário" data-tip="Fechar (Esc)" onClick={onClose}>
            <PixelIcon name="close-x" />
          </button>
        }
        size="xl"
        className="diary"
      >
        <div className="dj-body">
          <div className={`dj-rail${searching ? " dj-rail--searching" : ""}`}>
            <div className="dj-search">
              <PixelIcon name="search" />
              <input
                ref={searchRef}
                id="diario-busca"
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Buscar no diário"
                aria-label="Buscar no diário"
                aria-describedby="diario-busca-dica"
                autoComplete="off"
                spellCheck={false}
              />
            </div>
            <span id="diario-busca-dica" className="visually-hidden">
              Busca no que {characterName} sabe, nos NPCs que ela conhece e nas suas anotações. Nomes que ela não descobriu não
              entram.
            </span>
            <Tabs
              items={TABS.map((t) => ({
                id: t.id,
                icon: <PixelIcon name={t.icon} />,
                label: (
                  <>
                    <span className="dj-tab__l">{t.label}</span>
                    {counts[t.id] !== undefined ? (
                      <>
                        <span className="visually-hidden">, {counts[t.id]}</span>
                        <span className="dj-n" aria-hidden="true">
                          {counts[t.id]}
                        </span>
                      </>
                    ) : null}
                  </>
                ),
              }))}
              value={tab}
              onChange={changeTab}
              label="Seções do diário"
              idPrefix={PREFIX}
              orientation={narrow ? "horizontal" : "vertical"}
              bothAxes
              className="dj-tabs"
            />
          </div>
          <div ref={mainRef} className="dj-main surface-parchment">
            {searching ? (
              <section className="dj-view" aria-label="Resultados da busca">
                {results ? (
                  <SearchView query={query} results={results} knowledge={knowledge} onClear={clearSearch} />
                ) : knowledgeError || cardsError || notesError ? (
                  <LoadError what="o Diário" error={(knowledgeError ?? cardsError ?? notesError)!} onRetry={() => void Promise.all([loadKnowledge(), loadCards(), loadNotes()])} />
                ) : (
                  <Loading />
                )}
              </section>
            ) : (
              TABS.map((t) => (
                <TabPanel key={t.id} idPrefix={PREFIX} id={t.id} selected={tab === t.id} className="dj-view">
                  {open && tab === t.id ? tabContent(t.id) : null}
                </TabPanel>
              ))
            )}
          </div>
        </div>
        <p className="visually-hidden" aria-live="polite" aria-atomic="true" data-testid="diario-live">
          {live.text}
          {live.n % 2 ? "​" : ""}
        </p>
      </Dialog>
      <Dialog
        open={open && asking !== null && sheet !== undefined}
        onClose={() => setAsking(null)}
        title="Tem certeza?"
        role="alertdialog"
        className="diary-ask"
        closeOnBackdrop
        initialFocusRef={cancelRef}
        description={
          asking && sheet ? (
            <p>
              Espiar {BLOCK_WHAT[asking]} {namer.of(sheet)} é <b>spoiler</b>: {characterName} não sabe disso, e depois de ler não
              dá para desler, mesmo escondendo de novo. Espiar não muda a história: a personagem continua sem saber, e o Narrador
              recebe o mesmo.
            </p>
          ) : null
        }
        actions={
          <>
            <Button ref={cancelRef} onClick={() => setAsking(null)}>
              Cancelar
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                const block = asking;
                setAsking(null);
                if (block) void peek(block, true);
              }}
            >
              Revelar mesmo assim
            </Button>
          </>
        }
      />
    </DiaryContext.Provider>
  );
}
