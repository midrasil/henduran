import { useState, type FormEvent } from "react";

import type { DiaryNote } from "../../../api/diary";
import { useDiary } from "./DiaryContext";
import { DjButton, EmptyBox, NoteItem } from "./parts";

/** Aba Anotações: só do jogador. Nova anotação com "Sobre" (um NPC, pelo vínculo que já existe). */
export function NotesView({ notes }: { notes: DiaryNote[] }) {
  const { cards, namer, notes: api, announce } = useDiary();
  const [draft, setDraft] = useState("");
  const [about, setAbout] = useState("");
  const ordered = [...notes].sort((a, b) => b.id - a.id);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text) {
      document.getElementById("diario-nova-nota")?.focus();
      announce("Escreva algo antes de salvar");
      return;
    }
    if (await api.create(text, about ? Number(about) : null)) {
      setDraft("");
      setAbout("");
    }
  };

  return (
    <>
      <h3 className="dj-ttl">
        Anotações{ordered.length ? <span className="dj-cnt">{ordered.length}</span> : null}
      </h3>
      <p className="dj-lead">Só você escreve aqui. O Narrador não lê suas anotações, a menos que você as comente no chat.</p>
      <form className="dj-nform" onSubmit={(e) => void submit(e)}>
        <label className="dj-st" htmlFor="diario-nova-nota">
          Nova anotação
        </label>
        <textarea
          id="diario-nova-nota"
          rows={3}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Uma pista, uma dúvida, um plano…"
          maxLength={2000}
        />
        <div className="dj-nrow">
          <label>
            Sobre
            <select value={about} onChange={(e) => setAbout(e.target.value)}>
              <option value="">ninguém em especial</option>
              {cards.map((c) => (
                <option key={c.id} value={String(c.id)}>
                  {namer.a11y(c)}
                </option>
              ))}
            </select>
          </label>
          <DjButton type="submit" variant="primary" disabled={api.busy}>
            Salvar anotação
          </DjButton>
        </div>
      </form>
      {api.error ? (
        <p className="dj-error" role="alert">
          Não foi possível salvar: {api.error}
        </p>
      ) : null}
      {ordered.length ? (
        <ul className="dj-notes" aria-label="Suas anotações">
          {ordered.map((n) => (
            <NoteItem key={n.id} note={n} />
          ))}
        </ul>
      ) : (
        <EmptyBox title="Nenhuma anotação ainda.">
          <p>Anote pistas, dúvidas e planos. Só você lê: o Narrador não vê o que está aqui.</p>
        </EmptyBox>
      )}
    </>
  );
}
