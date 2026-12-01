import type { ReactNode } from "react";

import type { KnowledgeGroup, KnowledgeItem } from "../../../api/diary";
import { useDiary } from "./DiaryContext";
import { ORIGIN_LABEL, sceneText, type GroupBy, type OriginFilter } from "./diaryText";
import { DjButton, EmptyBox, KnowledgeRow, NpcName } from "./parts";

const GROUPS: [GroupBy, string][] = [
  ["assunto", "Assunto"],
  ["cena", "Cena"],
  ["pessoa", "Pessoa"],
];
const ORIGINS: [OriginFilter, string][] = [
  ["todas", "Todas"],
  ["viu", "Viu"],
  ["ouviu dizer", "Ouviu dizer"],
  ["suspeita", "Suspeita"],
];

/** Grupo de botões com estado pressionado (`aria-pressed`). */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
  showLabel = true,
  counts,
  attr,
}: {
  label: string;
  options: [T, string][];
  value: T;
  onChange: (v: T) => void;
  showLabel?: boolean;
  counts?: Partial<Record<T, number>>;
  /** Marca de cada botão (`data-seg`), para devolver o foco a ele. */
  attr: string;
}) {
  return (
    <div className="dj-seg" role="group" aria-label={label}>
      {showLabel ? (
        <span className="dj-seg__lab" aria-hidden="true">
          {label}
        </span>
      ) : null}
      {options.map(([id, text]) => (
        <button key={id} type="button" aria-pressed={value === id} data-seg={`${attr}-${id}`} onClick={() => onChange(id)}>
          {text}
          {counts && counts[id] !== undefined ? (
            <>
              {" "}
              <span className="dj-c">{counts[id]}</span>
            </>
          ) : null}
        </button>
      ))}
    </div>
  );
}

interface Group {
  key: string;
  title: ReactNode;
  items: KnowledgeItem[];
  person?: number;
}

function grouped(subjects: KnowledgeGroup[], list: Set<number>, by: GroupBy, titles: ReadonlyMap<number, string>, order: readonly { id: number }[]): Group[] {
  const all = subjects.flatMap((g) => g.items.filter((k) => list.has(k.id)).map((k) => ({ k, subject: g.subject })));
  if (by === "assunto") {
    return subjects
      .map((g) => ({ key: `s-${g.subject}`, title: g.subject, items: g.items.filter((k) => list.has(k.id)) }))
      .filter((g) => g.items.length);
  }
  if (by === "cena") {
    const map = new Map<string, Group>();
    [...all]
      .sort((a, b) => (b.k.scene_number ?? -1) - (a.k.scene_number ?? -1))
      .forEach(({ k }) => {
        const key = `c-${k.scene_number ?? "x"}`;
        if (!map.has(key)) map.set(key, { key, title: sceneText(k.scene_number, k.scene_id, titles) ?? "Sem Cena", items: [] });
        map.get(key)!.items.push(k);
      });
    return [...map.values()];
  }
  const out: Group[] = [];
  for (const npc of order) {
    const items = all.filter(({ k }) => k.people.some((p) => p.id === npc.id)).map(({ k }) => k);
    if (items.length) out.push({ key: `p-${npc.id}`, title: null, items, person: npc.id });
  }
  const loose = all.filter(({ k }) => k.people.length === 0).map(({ k }) => k);
  if (loose.length) out.push({ key: "p-none", title: "Sem pessoa ligada", items: loose });
  return out;
}

export interface KnowledgeViewProps {
  subjects: KnowledgeGroup[];
  group: GroupBy;
  origin: OriginFilter;
  onGroup: (g: GroupBy) => void;
  onOrigin: (o: OriginFilter) => void;
}

/** Aba "O que sei": a única lista de fatos do Diário, agrupada e filtrada pela origem. Só leitura. */
export function KnowledgeView({ subjects, group, origin, onGroup, onOrigin }: KnowledgeViewProps) {
  const { characterName, titles, cards } = useDiary();
  const all = subjects.flatMap((g) => g.items);
  const heading = (count?: string) => (
    <h3 className="dj-ttl">
      O que sei{count ? <span className="dj-cnt">{count}</span> : null}
    </h3>
  );
  if (!all.length) {
    return (
      <>
        {heading()}
        <EmptyBox title={`${characterName} ainda não descobriu nada.`}>
          <p>
            O que ela vir, ouvir dizer ou suspeitar nas Cenas aparece aqui, com a origem e a Cena. É o que a personagem sabe;
            o Narrador pode saber mais.
          </p>
        </EmptyBox>
      </>
    );
  }
  const list = all.filter((k) => origin === "todas" || k.origin === origin);
  const tools = (
    <div className="dj-tools">
      <Segmented label="Agrupar por" options={GROUPS} value={group} onChange={onGroup} attr="group" />
      <Segmented label="Origem" options={ORIGINS} value={origin} onChange={onOrigin} attr="origin" />
    </div>
  );
  const lead = (
    <p className="dj-lead">
      O que <b>{characterName}</b> descobriu, com a origem: <b>viu</b> (presenciou), <b>ouviu dizer</b> (alguém contou) ou{" "}
      <b>suspeita</b> (dedução dela, pode estar errada). O jogo registra a partir das Cenas; o Narrador pode saber mais.
    </p>
  );
  if (!list.length) {
    return (
      <>
        {heading(`0 de ${all.length} registros`)}
        {lead}
        {tools}
        <EmptyBox action={<DjButton onClick={() => onOrigin("todas")}>Mostrar todas as origens</DjButton>}>
          <p>Nenhum registro com a origem “{ORIGIN_LABEL[origin as keyof typeof ORIGIN_LABEL]}”.</p>
        </EmptyBox>
      </>
    );
  }
  const ids = new Set(list.map((k) => k.id));
  const groups = grouped(subjects, ids, group, titles, cards);
  return (
    <>
      {heading(list.length === all.length ? `${all.length} registros` : `${list.length} de ${all.length} registros`)}
      {lead}
      {tools}
      {groups.map((g, i) => {
        const npc = g.person !== undefined ? cards.find((c) => c.id === g.person) : undefined;
        return (
          <section key={g.key} className="dj-sec" data-group={g.key} aria-labelledby={`diario-grupo-${i}`}>
            <h4 className="dj-st" id={`diario-grupo-${i}`}>
              {npc ? <NpcName npc={npc} /> : g.title}
            </h4>
            <ul className="kn-list">
              {g.items.map((k) => (
                <KnowledgeRow key={k.id} item={k} scope="sei" {...(g.person !== undefined ? { skipId: g.person } : {})} />
              ))}
            </ul>
          </section>
        );
      })}
    </>
  );
}
