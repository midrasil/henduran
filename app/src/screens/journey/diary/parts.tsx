import { useState, type ComponentPropsWithRef, type FormEvent, type ReactNode } from "react";

import type { DiaryNote, KnowledgeItem, KnowledgeOrigin, NpcPerson } from "../../../api/diary";
import { PixelIcon } from "../../../ui";
import { useDiary } from "./DiaryContext";
import { highlightParts, ORIGIN_CLASS, ORIGIN_ICON, ORIGIN_LABEL, sceneText } from "./diaryText";

/** Botão do pergaminho do Diário (`.dj-btn` do protótipo): normal, primário, perigo ou link. */
export function DjButton({ variant, className, type = "button", ...rest }: ComponentPropsWithRef<"button"> & { variant?: "primary" | "danger" | "link" }) {
  return <button type={type} className={["dj-btn", variant ? `dj-btn--${variant}` : "", className ?? ""].filter(Boolean).join(" ")} {...rest} />;
}

/** Data e hora curtas da anotação, como no protótipo: "30/11, 21:14". */
export function noteTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}, ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** Texto com o termo da busca destacado (`<mark>`). */
export function Hl({ text }: { text: string | null | undefined }) {
  const { query } = useDiary();
  if (!text) return null;
  const parts = highlightParts(text, query);
  return (
    <>
      {parts.map((p, i) => (p.hit ? <mark key={i}>{p.text}</mark> : <span key={i}>{p.text}</span>))}
    </>
  );
}

/** Origem por ícone, texto e borda (a cor só reforça). */
export function OriginTag({ origin }: { origin: KnowledgeOrigin }) {
  return (
    <span className="kn-src">
      <PixelIcon name={ORIGIN_ICON[origin] ?? "question"} />
      <span>{ORIGIN_LABEL[origin] ?? origin}</span>
    </span>
  );
}

export function NewMark({ children = "novo" }: { children?: ReactNode }) {
  return <i className="dj-new">{children}</i>;
}

/**
 * Nome de quem aparece numa lista ou num chip: o nome, ou só o identificador em minúscula, com o
 * texto oculto ", nome desconhecido". O nome não descoberto nunca chega aqui.
 */
export function NpcName({ npc }: { npc: NpcPerson }) {
  const { namer } = useDiary();
  if (namer.known(npc)) return <>{namer.label(npc)}</>;
  return (
    <>
      <span className="alias">{namer.alias(npc)}</span>
      <span className="visually-hidden">, nome desconhecido</span>
    </>
  );
}

/** Chip de uma pessoa ligada a um registro: abre a ficha dela. */
export function PersonChip({ person, returnTo }: { person: NpcPerson; returnTo?: string }) {
  const { openNpc } = useDiary();
  return (
    <button type="button" className="dj-who" data-chip={returnTo} onClick={() => openNpc(person.id, returnTo ? `[data-chip="${returnTo}"]` : undefined)}>
      <span className="visually-hidden">Ver a ficha de</span> <NpcName npc={person} />
    </button>
  );
}

/** Um registro do "O que sei" (o mesmo na aba, na ficha do NPC e na busca). */
export function KnowledgeRow({ item, skipId, scope }: { item: KnowledgeItem; skipId?: number; scope: string }) {
  const { titles } = useDiary();
  const people = item.people.filter((p) => p.id !== skipId);
  const scene = sceneText(item.scene_number, item.scene_id, titles);
  return (
    <li className={`kn kn-${ORIGIN_CLASS[item.origin] ?? "suspeita"}`}>
      <OriginTag origin={item.origin} />
      <div>
        <p className="kn-t">
          <Hl text={item.text} />
        </p>
        <p className="kn-m">
          {scene ? <span>{scene}</span> : null}
          {people.map((p) => (
            <PersonChip key={p.id} person={p} returnTo={`${scope}-${item.id}-${p.id}`} />
          ))}
          {item.new ? <NewMark /> : null}
        </p>
      </div>
    </li>
  );
}

export function EmptyBox({ title, children, action }: { title?: ReactNode; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="dj-empty">
      {title ? <p className="dj-empty__t">{title}</p> : null}
      {children}
      {action}
    </div>
  );
}

export function LoadError({ what, error, onRetry }: { what: string; error: string; onRetry: () => void }) {
  return (
    <div className="dj-error" role="alert">
      <p>
        Não foi possível carregar {what}: {error}
      </p>
      <DjButton onClick={onRetry}>
        Tentar de novo
      </DjButton>
    </div>
  );
}

export const Loading = () => <p className="dj-none">Carregando…</p>;

/** Uma anotação, com Editar e Apagar (a confirmação fica na própria anotação). */
export function NoteItem({ note, showAbout = true }: { note: DiaryNote; showAbout?: boolean }) {
  const { notes, cards } = useDiary();
  const [draft, setDraft] = useState(note.text);
  const editing = notes.editing === note.id;
  const confirming = notes.confirming === note.id;
  const about = showAbout && note.npc_id !== null ? cards.find((c) => c.id === note.npc_id) : undefined;
  const when = noteTime(note.created_at);
  const edited = note.updated_at !== note.created_at ? ` · editada ${noteTime(note.updated_at)}` : "";

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text) return;
    await notes.save(note.id, text);
  };

  return (
    <li className="dj-note" data-note={note.id}>
      {editing ? (
        <form className="dj-nform" onSubmit={(e) => void submit(e)}>
          <textarea
            rows={3}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            aria-label="Editar a anotação"
            maxLength={2000}
            data-note-edit={note.id}
          />
          <div className="dj-acts">
            <DjButton type="submit" variant="primary" disabled={!draft.trim() || notes.busy}>
              Salvar
            </DjButton>
            <DjButton onClick={notes.cancelEdit}>
              Cancelar
            </DjButton>
          </div>
        </form>
      ) : (
        <p className="dj-note__t">
          <Hl text={note.text} />
        </p>
      )}
      <div className="dj-nm">
        <span>
          {when}
          {edited}
        </span>
        {about ? <PersonChip person={about} returnTo={`nota-${note.id}`} /> : null}
      </div>
      {editing ? null : (
        <div className="dj-acts">
          {confirming ? (
            <>
              <span role="alert">Apagar esta anotação?</span>
              <DjButton variant="danger" disabled={notes.busy} onClick={() => void notes.remove(note.id)}>
                Apagar
              </DjButton>
              <DjButton onClick={notes.cancelDelete} data-note-cancel={note.id}>
                Cancelar
              </DjButton>
            </>
          ) : (
            <>
              <DjButton
               
                disabled={notes.busy}
                aria-label={`Editar a anotação de ${when}`}
                data-note-editbtn={note.id}
                onClick={() => {
                  setDraft(note.text);
                  notes.startEdit(note.id);
                }}
              >
                Editar
              </DjButton>
              <DjButton
               
                variant="link"
                disabled={notes.busy}
                aria-label={`Apagar a anotação de ${when}`}
                data-note-delbtn={note.id}
                onClick={() => notes.askDelete(note.id)}
              >
                Apagar
              </DjButton>
            </>
          )}
        </div>
      )}
    </li>
  );
}
