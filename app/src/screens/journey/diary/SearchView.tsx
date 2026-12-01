import type { KnowledgeGroup } from "../../../api/diary";
import type { SearchResults } from "./diarySearch";
import { useDiary } from "./DiaryContext";
import { plural } from "./diaryText";
import { DjButton, EmptyBox, Hl, KnowledgeRow, NoteItem } from "./parts";
import { PersonRow } from "./PeopleView";

/** Resultados da busca, agrupados em NPCs, O que sei e Anotações, com o termo destacado. */
export function SearchView({
  query,
  results,
  knowledge,
  onClear,
}: {
  query: string;
  results: SearchResults;
  knowledge: KnowledgeGroup[] | null;
  onClear: () => void;
}) {
  const { characterName } = useDiary();
  const q = query.trim();
  const heading = (
    <h3 className="dj-ttl">
      Busca: “{q}”<span className="dj-cnt">{results.total ? plural(results.total, "resultado", "resultados") : "nenhum resultado"}</span>
    </h3>
  );
  const clear = (
    <DjButton onClick={onClear}>
      Limpar a busca
    </DjButton>
  );
  if (!results.total) {
    return (
      <>
        {heading}
        <EmptyBox title="Nada encontrado." action={clear}>
          <p>Confira a grafia ou tente outra palavra, como um lugar, um objeto ou o jeito de alguém.</p>
          <p>
            A busca olha o que {characterName} sabe, os NPCs que ela conhece e as suas anotações. Nomes que ela ainda não
            descobriu não entram.
          </p>
        </EmptyBox>
      </>
    );
  }
  return (
    <>
      {heading}
      <div>{clear}</div>
      {results.npcs.length ? (
        <section className="dj-sec" aria-label={`NPCs (${results.npcs.length})`}>
          <h4 className="dj-st">NPCs ({results.npcs.length})</h4>
          <ul className="npl dj-rows-scope">
            {results.npcs.map(({ card, snippet }) => (
              <PersonRow
                key={card.id}
                card={card}
                knowledge={knowledge}
                detail={
                  <span className="npr-s">
                    <Hl text={snippet} />
                  </span>
                }
              />
            ))}
          </ul>
        </section>
      ) : null}
      {results.knowledge.length ? (
        <section className="dj-sec" aria-label={`O que sei (${results.knowledge.length})`}>
          <h4 className="dj-st">O que sei ({results.knowledge.length})</h4>
          <ul className="kn-list">
            {results.knowledge.map((k) => (
              <KnowledgeRow key={k.id} item={k} scope="busca" />
            ))}
          </ul>
        </section>
      ) : null}
      {results.notes.length ? (
        <section className="dj-sec" aria-label={`Anotações (${results.notes.length})`}>
          <h4 className="dj-st">Anotações ({results.notes.length})</h4>
          <ul className="dj-notes">
            {results.notes.map((n) => (
              <NoteItem key={n.id} note={n} />
            ))}
          </ul>
        </section>
      ) : null}
    </>
  );
}
