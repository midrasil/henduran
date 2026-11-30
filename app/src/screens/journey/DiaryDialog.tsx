import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import type { BackendInfo } from "../../api/backend";
import {
  createNote,
  deleteNote,
  fetchKnowledge,
  fetchNotes,
  fetchNpc,
  fetchNpcs,
  peekNpc,
  updateNote,
  type DiaryNote,
  type KnowledgeGroup,
  type KnowledgeOrigin,
  type NpcBlock,
  type NpcCard,
  type NpcFilter,
  type NpcSheet,
} from "../../api/diary";
import { describeError, formatSavedAt } from "../../lib/format";
import { Button, Dialog, PixelIcon, TabPanel, Tabs, type PixelIconName } from "../../ui";
import "./DiaryDialog.css";

export type DiaryTab = "notas" | "sei" | "npcs";
type NpcTab = "narrativa" | "stats";

const TABS: { id: DiaryTab; label: string; icon: PixelIconName }[] = [
  { id: "notas", label: "Anotações", icon: "tab-goal" },
  { id: "sei", label: "O que sei", icon: "tab-conviction" },
  { id: "npcs", label: "NPCs que conheço", icon: "tab-description" },
];
const PREFIX = "diario";
const NPC_PREFIX = "diario-npc";

const FILTERS: { id: NpcFilter; label: string }[] = [
  { id: "todos", label: "Todos" },
  { id: "nesta_cena", label: "Nesta Cena" },
  { id: "fora_da_cena", label: "Fora da Cena" },
];

/** Rótulo da origem de um fato ou da confiança de uma memória (o texto diz o tipo; a cor só reforça). */
export const ORIGIN_LABEL: Record<KnowledgeOrigin, string> = {
  viu: "viu pessoalmente",
  "ouviu dizer": "ouviu dizer",
  suspeita: "suspeita",
};
const ORIGIN_CLASS: Record<KnowledgeOrigin, string> = { viu: "viu", "ouviu dizer": "ouviu", suspeita: "suspeita" };

/** Títulos e artigos dos blocos que a personagem descobre aos poucos (decisão de 2026-11-30). */
const BLOCK_TITLE: Record<NpcBlock, string> = { personalidade: "Personalidade e voz", motivacoes: "Motivações", segredo: "Segredo" };
const BLOCK_WHAT: Record<NpcBlock, string> = { personalidade: "a personalidade", motivacoes: "as motivações", segredo: "o segredo" };
const ATTITUDE_LABEL: Record<string, string> = { cordial: "Cordial", neutra: "Neutra", desconfiada: "Desconfiada" };

/** "Cena N": o número da Cena (a ordem, como nos Arcos); sem número, o id. */
export const sceneLabel = (number: number | null | undefined, id: number | null | undefined) =>
  number != null ? `Cena ${number}` : id != null ? `Cena ${id}` : null;

const firstName = (name: string) => name.split(/[,\s]/)[0] || name;

function OriginTag({ origin }: { origin: KnowledgeOrigin }) {
  return <i className={`dtag dtag--${ORIGIN_CLASS[origin] ?? "suspeita"}`}>{ORIGIN_LABEL[origin] ?? origin}</i>;
}

function SceneTag({ number, id }: { number: number | null; id: number | null }) {
  const label = sceneLabel(number, id);
  return label ? <i className="dsc">{label}</i> : null;
}

function LoadError({ what, error, onRetry }: { what: string; error: string; onRetry: () => void }) {
  return (
    <div className="diary__error" role="alert">
      <p className="callout callout--danger">
        Não foi possível carregar {what}: {error}
      </p>
      <Button size="sm" onClick={onRetry}>
        Tentar de novo
      </Button>
    </div>
  );
}

/* ------------------------------------------------------------------ Anotações */

function NotesTab({ info, characterName }: { info: BackendInfo; characterName: string }) {
  const [notes, setNotes] = useState<DiaryNote[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [editing, setEditing] = useState<{ id: number; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      setNotes((await fetchNotes(info)).notes);
    } catch (e) {
      setError(describeError(e));
    }
  }, [info]);

  useEffect(() => {
    void load();
  }, [load]);

  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setActionError(null);
    try {
      await work();
      await load();
      return true;
    } catch (e) {
      setActionError(describeError(e));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text) return;
    if (await run(() => createNote(info, text))) setDraft("");
  };

  const saveEdit = async (event: FormEvent) => {
    event.preventDefault();
    if (!editing) return;
    const text = editing.text.trim();
    if (!text) return;
    if (await run(() => updateNote(info, editing.id, text))) setEditing(null);
  };

  const ordered = notes ? [...notes].sort((a, b) => b.id - a.id) : null;
  return (
    <>
      <p className="dhelp">
        Seu diário é seu: só você escreve aqui. O Narrador não lê estas anotações, a menos que você as comente no chat.
      </p>
      <form className="dform" onSubmit={(e) => void submit(e)}>
        <textarea
          rows={3}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Anote uma pista, uma dúvida ou um plano…"
          aria-label="Nova anotação"
          maxLength={2000}
        />
        <Button type="submit" variant="primary" disabled={!draft.trim() || busy}>
          Salvar anotação
        </Button>
      </form>
      {actionError ? (
        <p className="callout callout--danger" role="alert">
          Não foi possível salvar: {actionError}
        </p>
      ) : null}
      {error ? <LoadError what="as anotações" error={error} onRetry={() => void load()} /> : null}
      {!error && ordered === null ? <p className="dhelp">Carregando…</p> : null}
      {ordered ? (
        <ul className="dnotes" aria-label={`Anotações de ${characterName}`}>
          {ordered.length === 0 ? (
            <li>
              <p>Nenhuma anotação ainda.</p>
            </li>
          ) : null}
          {ordered.map((n) => (
            <li key={n.id}>
              <span className="dat">
                {formatSavedAt(n.created_at)}
                {n.updated_at !== n.created_at ? ` · editada ${formatSavedAt(n.updated_at)}` : ""}
              </span>
              {editing?.id === n.id ? (
                <form className="dform" onSubmit={(e) => void saveEdit(e)}>
                  <textarea
                    rows={3}
                    value={editing.text}
                    onChange={(e) => setEditing({ id: n.id, text: e.target.value })}
                    aria-label="Editar anotação"
                    maxLength={2000}
                    autoFocus
                  />
                  <span className="drow">
                    <Button type="submit" variant="primary" size="sm" disabled={!editing.text.trim() || busy}>
                      Salvar
                    </Button>
                    <Button size="sm" onClick={() => setEditing(null)}>
                      Cancelar
                    </Button>
                  </span>
                </form>
              ) : (
                <>
                  <p className="dnote__text">{n.text}</p>
                  <span className="drow">
                    <Button size="sm" onClick={() => setEditing({ id: n.id, text: n.text })} disabled={busy}>
                      Editar
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => void run(() => deleteNote(info, n.id))} disabled={busy}>
                      Apagar
                    </Button>
                  </span>
                </>
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </>
  );
}

/* ------------------------------------------------------------------ O que sei */

function KnowledgeTab({ info, characterName }: { info: BackendInfo; characterName: string }) {
  const [groups, setGroups] = useState<KnowledgeGroup[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setGroups((await fetchKnowledge(info)).subjects);
    } catch (e) {
      setError(describeError(e));
    }
  }, [info]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <p className="dhelp">
        O que {characterName} descobriu até agora, com a origem de cada informação. É o que a <b>personagem</b> sabe; o
        Narrador pode saber mais.
      </p>
      {error ? <LoadError what="o que você sabe" error={error} onRetry={() => void load()} /> : null}
      {!error && groups === null ? <p className="dhelp">Carregando…</p> : null}
      {groups && groups.length === 0 ? (
        <p className="dunk">Nada ainda. O que {characterName} descobrir nas Cenas aparece aqui.</p>
      ) : null}
      {groups?.map((g) => (
        <section key={g.subject} className="diary__group" aria-label={g.subject}>
          <h4 className="sheet-sec__title">{g.subject}</h4>
          <ul className="dfacts">
            {g.items.map((f) => (
              <li key={f.id}>
                <span>{f.text}</span>
                <span className="dtags">
                  <OriginTag origin={f.origin} />
                  <SceneTag number={f.scene_number} id={f.scene_id} />
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}

/* ------------------------------------------------------------------ NPCs que conheço */

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="nsec" aria-label={title}>
      <h5 className="sheet-sec__title">{title}</h5>
      {children}
    </section>
  );
}

function Unknown({ children = "Você ainda não sabe." }: { children?: ReactNode }) {
  return <span className="dunk">{children}</span>;
}

/** Um bloco que a personagem descobre aos poucos: escondido, espiado (spoiler) ou descoberto. */
function DiscoveryBlock({
  sheet,
  block,
  characterName,
  onAsk,
  onHide,
  busy,
  children,
}: {
  sheet: NpcSheet;
  block: NpcBlock;
  characterName: string;
  onAsk: (block: NpcBlock) => void;
  onHide: (block: NpcBlock) => void;
  busy: boolean;
  children: ReactNode;
}) {
  const found = sheet.discovered.find((d) => d.block === block);
  const peeked = sheet.peeked.includes(block);
  const title = BLOCK_TITLE[block];
  if (found) {
    const where = sceneLabel(found.scene_number, found.scene_id);
    return (
      <Section title={title}>
        {children}
        <p className="dsm">{where ? `Descoberto na ${where}.` : "Descoberto."}</p>
      </Section>
    );
  }
  const label = peeked ? `Esconder ${BLOCK_WHAT[block]} de novo` : `Revelar ${BLOCK_WHAT[block]} (spoiler)`;
  return (
    <section className={`dsecret${peeked ? " dsecret--open" : ""}`} aria-label={title}>
      <span className="dshead">
        <h5 className="sheet-sec__title">{title}</h5>
        <button
          type="button"
          className="eye-btn tip-end"
          aria-label={label}
          data-tip={label}
          aria-pressed={peeked}
          disabled={busy}
          onClick={() => (peeked ? onHide(block) : onAsk(block))}
        >
          <PixelIcon name={peeked ? "eye-off" : "eye"} />
        </button>
      </span>
      {peeked ? (
        <>
          {children}
          <small className="dspoiler">Spoiler: {characterName} ainda não descobriu isto na história.</small>
        </>
      ) : (
        <Unknown />
      )}
    </section>
  );
}

function Field({ label, value, empty = "Ainda não sabido." }: { label: string; value: string | null | undefined; empty?: string }) {
  return (
    <div className="kv__row">
      <dt>{label}</dt>
      <dd>{value ? value : <span className="kv__empty">{empty}</span>}</dd>
    </div>
  );
}

function NpcNarrative({
  info,
  sheet,
  characterName,
  onAsk,
  onHide,
  busy,
  onChanged,
}: {
  info: BackendInfo;
  sheet: NpcSheet;
  characterName: string;
  onAsk: (block: NpcBlock) => void;
  onHide: (block: NpcBlock) => void;
  busy: boolean;
  onChanged: () => Promise<void>;
}) {
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [noteError, setNoteError] = useState<string | null>(null);
  const block = (b: NpcBlock, children: ReactNode) => (
    <DiscoveryBlock sheet={sheet} block={b} characterName={characterName} onAsk={onAsk} onHide={onHide} busy={busy}>
      {children}
    </DiscoveryBlock>
  );
  const presence = sheet.presence;
  const hasState = presence && (presence.posture || presence.position || presence.holding || presence.mood);

  const saveNote = async (event: FormEvent) => {
    event.preventDefault();
    const text = note.trim();
    if (!text) return;
    setSaving(true);
    setNoteError(null);
    try {
      await createNote(info, text, sheet.id);
      setNote("");
      await onChanged();
    } catch (e) {
      setNoteError(describeError(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <Section title="Identidade">
        <dl className="kv">
          <Field label="Aparência" value={sheet.appearance} empty="Ainda não descrita." />
          <Field label="Costuma estar" value={sheet.home_place_name} />
        </dl>
      </Section>
      {block(
        "personalidade",
        <>
          {sheet.traits.length ? (
            <div className="chipsd" aria-label="Traços">
              {sheet.traits.map((t) => (
                <span key={t}>{t}</span>
              ))}
            </div>
          ) : null}
          <dl className="kv">
            <Field label="Voz" value={sheet.voice} empty="Nada registrado." />
            <Field label="Trejeitos" value={sheet.mannerisms} empty="Nada registrado." />
            <Field label="Nunca faria" value={sheet.never_would} empty="Nada registrado." />
          </dl>
          {sheet.sample_line ? <p className="dquote">{sheet.sample_line}</p> : null}
        </>,
      )}
      {block(
        "motivacoes",
        <dl className="kv">
          <Field label="Quer" value={sheet.wants} empty="Nada registrado." />
          <Field label="Teme" value={sheet.fears} empty="Nada registrado." />
        </dl>,
      )}
      {block("segredo", sheet.secret ? <p className="dprose">{sheet.secret}</p> : <Unknown>Nenhum segredo registrado.</Unknown>)}
      <Section title="O que sabe e lembra">
        {sheet.memories.length ? (
          <ul className="dfacts">
            {sheet.memories.map((m) => (
              <li key={m.id}>
                <span>{m.text}</span>
                <span className="dtags">
                  <OriginTag origin={m.confidence} />
                  <SceneTag number={m.scene_number} id={m.scene_id} />
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <Unknown>Ainda não lembra de nada.</Unknown>
        )}
      </Section>
      <Section title="Relações">
        <dl className="kv">
          <Field label="Com você" value={ATTITUDE_LABEL[sheet.attitude] ?? sheet.attitude} />
        </dl>
      </Section>
      <Section title="Estado atual">
        {hasState || sheet.state ? (
          <dl className="kv">
            {presence?.position ? <Field label="Onde" value={presence.position} /> : null}
            {presence?.posture ? <Field label="Postura" value={presence.posture} /> : null}
            {presence?.mood ? <Field label="Humor" value={presence.mood} /> : null}
            {presence?.holding ? <Field label="Carrega" value={presence.holding} /> : null}
            {sheet.state ? <Field label="Situação" value={sheet.state} /> : null}
          </dl>
        ) : (
          <Unknown>{sheet.in_scene ? "Nada anotado nesta Cena ainda." : "Não está nesta Cena."}</Unknown>
        )}
      </Section>
      <Section title="Suas anotações sobre este personagem">
        {sheet.notes.length ? (
          <ul className="dnotes dnotes--compact">
            {[...sheet.notes].reverse().map((n) => (
              <li key={n.id}>
                <span className="dat">{formatSavedAt(n.created_at)}</span>
                <p className="dnote__text">{n.text}</p>
              </li>
            ))}
          </ul>
        ) : null}
        <form className="dform" onSubmit={(e) => void saveNote(e)}>
          <textarea
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            aria-label={`Nova anotação sobre ${sheet.name}`}
            placeholder="O que você quer lembrar sobre esta pessoa…"
            maxLength={2000}
          />
          <Button type="submit" size="sm" disabled={!note.trim() || saving}>
            Salvar
          </Button>
        </form>
        {noteError ? (
          <p className="callout callout--danger" role="alert">
            Não foi possível salvar: {noteError}
          </p>
        ) : null}
      </Section>
    </>
  );
}

function NpcsTab({ info, characterName }: { info: BackendInfo; characterName: string }) {
  const [filter, setFilter] = useState<NpcFilter>("todos");
  const [list, setList] = useState<NpcCard[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [sheet, setSheet] = useState<NpcSheet | null>(null);
  const [sheetError, setSheetError] = useState<string | null>(null);
  const [ntab, setNtab] = useState<NpcTab>("narrativa");
  const [asking, setAsking] = useState<NpcBlock | null>(null);
  const [peekBusy, setPeekBusy] = useState(false);
  const [peekError, setPeekError] = useState<string | null>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);

  const loadList = useCallback(async () => {
    setListError(null);
    try {
      const npcs = (await fetchNpcs(info, filter)).npcs;
      setList(npcs);
      setSelected((cur) => (cur !== null && npcs.some((n) => n.id === cur) ? cur : (npcs[0]?.id ?? null)));
    } catch (e) {
      setListError(describeError(e));
    }
  }, [info, filter]);

  const loadSheet = useCallback(async () => {
    if (selected === null) {
      setSheet(null);
      return;
    }
    setSheetError(null);
    try {
      setSheet((await fetchNpc(info, selected)).npc);
    } catch (e) {
      setSheetError(describeError(e));
    }
  }, [info, selected]);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  useEffect(() => {
    void loadSheet();
  }, [loadSheet]);

  const choose = (id: number) => {
    if (id !== selected) setNtab("narrativa");
    setSelected(id);
  };

  const peek = async (block: NpcBlock, peeked: boolean) => {
    if (!sheet) return;
    setPeekBusy(true);
    setPeekError(null);
    try {
      setSheet((await peekNpc(info, sheet.id, block, peeked)).npc);
    } catch (e) {
      setPeekError(describeError(e));
    } finally {
      setPeekBusy(false);
    }
  };

  const current = sheet && sheet.id === selected ? sheet : null;
  return (
    <>
      <p className="dhelp">
        Quem {characterName} já encontrou, com o que sabe sobre cada um. A ficha se abre conforme a história mostra quem cada
        pessoa é; o que ainda não foi descoberto fica escondido.
      </p>
      <div className="dnpcs">
        <div>
          <div className="dfil" role="group" aria-label="Filtrar NPCs">
            {FILTERS.map((f) => (
              <button
                key={f.id}
                type="button"
                className={`chip2d${filter === f.id ? " chip2d--on" : ""}`}
                aria-pressed={filter === f.id}
                onClick={() => setFilter(f.id)}
              >
                {f.label}
              </button>
            ))}
          </div>
          {listError ? <LoadError what="os NPCs" error={listError} onRetry={() => void loadList()} /> : null}
          {!listError && list === null ? <p className="dhelp">Carregando…</p> : null}
          {list ? (
            <ul className="dnlist" aria-label="NPCs">
              {list.length === 0 ? (
                <li>
                  <small>Ninguém neste filtro.</small>
                </li>
              ) : null}
              {list.map((n) => (
                <li key={n.id}>
                  <button
                    type="button"
                    className={n.id === selected ? "dnlist--on" : undefined}
                    aria-current={n.id === selected ? "true" : undefined}
                    onClick={() => choose(n.id)}
                  >
                    <b>{n.name}</b>
                    <small>{n.role}</small>
                    {n.in_scene ? <i className="dtag dtag--here">Nesta Cena</i> : null}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
        <div className="dndetail">
          {sheetError ? <LoadError what="a ficha" error={sheetError} onRetry={() => void loadSheet()} /> : null}
          {!current && !sheetError ? (
            <p className="dhelp">{list && list.length === 0 ? "Nenhum NPC para mostrar." : "Carregando…"}</p>
          ) : null}
          {current ? (
            <>
              <div className="nhead">
                <div>
                  <h4 className="nhead__name">{current.name}</h4>
                  <span className="nrole">{current.role}</span>
                </div>
                <span className="ntags">
                  {current.in_scene ? <i className="dtag dtag--here">Nesta Cena</i> : <i className="dtag">Fora da Cena</i>}
                  {current.little_known ? <i className="dtag dtag--suspeita">Pouco conhecido</i> : null}
                </span>
              </div>
              <Tabs
                items={[
                  { id: "narrativa" as NpcTab, label: "Narrativa" },
                  { id: "stats" as NpcTab, label: "Stats" },
                ]}
                value={ntab}
                onChange={setNtab}
                label={`Ficha de ${current.name}`}
                idPrefix={NPC_PREFIX}
                className="ntabs"
              />
              <TabPanel idPrefix={NPC_PREFIX} id="narrativa" selected={ntab === "narrativa"} className="npanel">
                {ntab === "narrativa" ? (
                  <>
                    {peekError ? (
                      <p className="callout callout--danger" role="alert">
                        Não foi possível mudar o que aparece: {peekError}
                      </p>
                    ) : null}
                    <NpcNarrative
                      info={info}
                      sheet={current}
                      characterName={characterName}
                      onAsk={setAsking}
                      onHide={(b) => void peek(b, false)}
                      busy={peekBusy}
                      onChanged={loadSheet}
                    />
                  </>
                ) : null}
              </TabPanel>
              <TabPanel idPrefix={NPC_PREFIX} id="stats" selected={ntab === "stats"} className="npanel">
                {ntab === "stats" ? (
                  <p className="dhelp">Ainda não definido: a ficha de regras do NPC vem da fatia 3 do Astra.</p>
                ) : null}
              </TabPanel>
            </>
          ) : null}
        </div>
      </div>
      <p className="dsm">
        O Aduran, o narrador geral, tem acesso a todas as fichas, inclusive aos segredos; o Narrador da Cena recebe as fichas
        de quem está presente.
      </p>
      <Dialog
        open={asking !== null && current !== null}
        onClose={() => setAsking(null)}
        title="Tem certeza?"
        role="alertdialog"
        tone="danger"
        closeOnBackdrop
        initialFocusRef={cancelRef}
        description={
          asking && current ? (
            <p>
              Revelar {BLOCK_WHAT[asking]} de {firstName(current.name)} é <b>spoiler</b>: na história, {characterName} ainda
              não sabe disso. Depois de ler, não dá para desler, mesmo que você esconda de novo.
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
    </>
  );
}

/* ------------------------------------------------------------------ janela */

export interface DiaryDialogProps {
  open: boolean;
  onClose: () => void;
  info: BackendInfo;
  characterName: string;
  /** Aba ao abrir (padrão: Anotações). */
  initialTab?: DiaryTab;
}

/**
 * Diário do jogador (09-tela-da-jornada.md, item 2.9): anotações, "O que sei" e NPCs que conheço,
 * no molde da Ficha completa. Lê o banco da Jornada pelo serviço (funciona sem modelo); cada aba
 * recarrega os dados ao ser aberta, e a ficha do NPC ao trocar de NPC.
 */
export function DiaryDialog({ open, onClose, info, characterName, initialTab = "notas" }: DiaryDialogProps) {
  const [tab, setTab] = useState<DiaryTab>(initialTab);
  return (
    <Dialog open={open} onClose={onClose} title={`Diário de ${characterName}`} size="xl" className="diary" actions={<Button onClick={onClose}>Fechar</Button>}>
      <div className="fsheet diary__sheet">
        <div className="fsheet__side">
          <span className="diary__icon">
            <PixelIcon name="diary" size={32} />
          </span>
          <div>
            <p className="fsheet__name">Diário</p>
            <p className="fsheet__concept">Anotações, o que {characterName} sabe e quem conhece</p>
          </div>
          <Tabs
            items={TABS.map((t) => ({ id: t.id, label: t.label, icon: <PixelIcon name={t.icon} /> }))}
            value={tab}
            onChange={setTab}
            label="Seções do diário"
            idPrefix={PREFIX}
            orientation="vertical"
            className="fsheet__tabs"
          />
        </div>
        {TABS.map((t) => (
          <TabPanel key={t.id} idPrefix={PREFIX} id={t.id} selected={tab === t.id} className="fsheet__main surface-parchment diary__main">
            {open && tab === t.id ? (
              <>
                <h3 className="fsheet__heading">{t.label}</h3>
                {t.id === "notas" ? <NotesTab info={info} characterName={characterName} /> : null}
                {t.id === "sei" ? <KnowledgeTab info={info} characterName={characterName} /> : null}
                {t.id === "npcs" ? <NpcsTab info={info} characterName={characterName} /> : null}
              </>
            ) : null}
          </TabPanel>
        ))}
      </div>
    </Dialog>
  );
}
