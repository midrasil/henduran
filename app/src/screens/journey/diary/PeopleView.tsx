import type { KeyboardEvent, ReactNode } from "react";

import type { KnowledgeGroup, NpcCard } from "../../../api/diary";
import { isNewSince, useDiary } from "./DiaryContext";
import { attitudeText, plural, seen, type PeopleFilter } from "./diaryText";
import { Segmented } from "./KnowledgeView";
import { EmptyBox, NewMark, NpcName } from "./parts";

const FILTERS: [PeopleFilter, string][] = [
  ["todos", "Todos"],
  ["nesta_cena", "Nesta Cena"],
  ["fora_da_cena", "Fora da Cena"],
];
export const FILTER_LABEL: Record<PeopleFilter, string> = { todos: "Todos", nesta_cena: "Nesta Cena", fora_da_cena: "Fora da Cena" };

export const passes = (filter: PeopleFilter, card: NpcCard) => filter === "todos" || (filter === "nesta_cena") === card.in_scene;

/** Marca de um NPC na lista: "nome novo" (nome descoberto desde a última abertura) ou "novo". */
export function newLabel(card: NpcCard, since: string | null | undefined, knowledge: KnowledgeGroup[] | null): string | null {
  if (card.name_new) return "nome novo";
  if (card.new) return "novo";
  if (card.discovered.some((d) => isNewSince(d.created_at, since))) return "novo";
  if (knowledge?.some((g) => g.items.some((k) => k.new && k.people.some((p) => p.id === card.id)))) return "novo";
  return null;
}

/** Setas para cima e para baixo (e Home e End) andam entre os itens da lista. */
function moveBetweenRows(event: KeyboardEvent<HTMLButtonElement>) {
  if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
  const scope = event.currentTarget.closest(".dj-rows-scope");
  if (!scope) return;
  const rows = Array.from(scope.querySelectorAll<HTMLButtonElement>("button.npr"));
  const i = rows.indexOf(event.currentTarget);
  const next =
    event.key === "Home" ? 0 : event.key === "End" ? rows.length - 1 : Math.max(0, Math.min(rows.length - 1, i + (event.key === "ArrowDown" ? 1 : -1)));
  event.preventDefault();
  rows[next]?.focus();
}

/** Uma linha de Conhecidos: nome (ou identificador), papel, presença, atitude, quanto se sabe e a marca. */
export function PersonRow({ card, knowledge, detail }: { card: NpcCard; knowledge: KnowledgeGroup[] | null; detail?: ReactNode }) {
  const { characterName, openNpc, since, sheets } = useDiary();
  const pages = card.discovered.length;
  const position = sheets[card.id]?.presence?.position;
  const presence = card.in_scene
    ? `Nesta Cena${position ? `: ${position}` : ""}`
    : `Fora da Cena${card.last_seen_scene_number != null ? ` · ${seen(card.article)} na Cena ${card.last_seen_scene_number}` : ""}`;
  const mark = newLabel(card, since, knowledge);
  return (
    <li>
      <button type="button" className="npr" data-npc-row={card.id} onClick={() => openNpc(card.id, `[data-npc-row="${card.id}"]`)} onKeyDown={moveBetweenRows}>
        <span className="npr-c">
          <span className="npr-n">
            <NpcName npc={card} />
          </span>
          {detail ?? (card.role ? <span className="npr-s">{card.role}</span> : null)}
        </span>
        <span className="npr-c">
          <span className={`npr-s${card.in_scene ? " npr-s--here" : ""}`}>{presence}</span>
          <span className="npr-s">
            Atitude com você: <b>{attitudeText(card.attitude)}</b>
          </span>
        </span>
        <span className="npr-c">
          <span className="npr-s">
            {characterName} sabe {plural(card.knowledge_count, "coisa", "coisas")}
            {pages ? ` · ${pages} de 3 páginas` : ""}
          </span>
          {mark ? <NewMark>{mark}</NewMark> : null}
        </span>
      </button>
    </li>
  );
}

export interface PeopleViewProps {
  cards: NpcCard[];
  knowledge: KnowledgeGroup[] | null;
  filter: PeopleFilter;
  onFilter: (f: PeopleFilter) => void;
  /** A personagem está numa Cena aberta (texto do filtro vazio). */
  inScene: boolean;
}

/** Conhecidos: lista em largura total, agrupada em Nesta Cena e Fora da Cena. */
export function PeopleView({ cards, knowledge, filter, onFilter, inScene }: PeopleViewProps) {
  const { characterName } = useDiary();
  if (!cards.length) {
    return (
      <>
        <h3 className="dj-ttl">Conhecidos</h3>
        <EmptyBox title={`${characterName} ainda não conhece ninguém.`}>
          <p>Quem ela encontrar nas Cenas aparece aqui, e a ficha de cada um se preenche conforme ela descobre.</p>
        </EmptyBox>
      </>
    );
  }
  const counts = {
    todos: cards.length,
    nesta_cena: cards.filter((c) => c.in_scene).length,
    fora_da_cena: cards.filter((c) => !c.in_scene).length,
  };
  const list = cards.filter((c) => passes(filter, c));
  const none =
    filter === "nesta_cena"
      ? inScene
        ? `Ninguém além de ${characterName} nesta Cena.`
        : `${characterName} está Fora de Cena: ninguém está com ela agora.`
      : `Todos os que ${characterName} conhece estão nesta Cena.`;
  const groups: [string | null, NpcCard[]][] =
    filter === "todos"
      ? ([
          ["Nesta Cena", list.filter((c) => c.in_scene)],
          ["Fora da Cena", list.filter((c) => !c.in_scene)],
        ] as [string, NpcCard[]][]).filter((g) => g[1].length)
      : [[null, list]];
  return (
    <>
      <h3 className="dj-ttl">Conhecidos</h3>
      <Segmented label="Filtrar NPCs" options={FILTERS} value={filter} onChange={onFilter} showLabel={false} counts={counts} attr="filter" />
      {list.length ? (
        <div className="dj-rows-scope">
          {groups.map(([title, rows], i) => (
            <section key={title ?? "lista"} className="dj-sec" aria-labelledby={title ? `diario-conhecidos-${i}` : undefined}>
              {title ? (
                <h4 className="dj-st" id={`diario-conhecidos-${i}`}>
                  {title} <span className="dj-cnt">{rows.length}</span>
                </h4>
              ) : null}
              <ul className="npl" aria-label={title ?? FILTER_LABEL[filter]}>
                {rows.map((c) => (
                  <PersonRow key={c.id} card={c} knowledge={knowledge} />
                ))}
              </ul>
            </section>
          ))}
        </div>
      ) : (
        <p className="dj-none">{none}</p>
      )}
    </>
  );
}
