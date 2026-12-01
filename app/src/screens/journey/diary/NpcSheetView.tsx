import { useState, type FormEvent, type ReactNode } from "react";

import type { DiaryNote, NpcBlock, NpcSheet } from "../../../api/diary";
import { NPC_BLOCKS } from "../../../api/diary";
import { PixelIcon } from "../../../ui";
import { isNewSince, useDiary } from "./DiaryContext";
import { attitudeText, BLOCK_TITLE, BLOCK_WHAT, capitalize, GAP_HINT, sceneText, seen } from "./diaryText";
import { DjButton, Hl, KnowledgeRow, NewMark, NoteItem, OriginTag } from "./parts";

export const SHEET_HEADING_ID = "diario-npc-nome";

/** Conteúdo de um bloco da ficha (descoberto ou espiado). */
export function BlockBody({ sheet, block }: { sheet: NpcSheet; block: NpcBlock }) {
  if (block === "personalidade") {
    return (
      <>
        {sheet.traits.length ? (
          <div className="dj-traits" aria-label="Traços">
            {sheet.traits.map((t) => (
              <span key={t}>
                <Hl text={t} />
              </span>
            ))}
          </div>
        ) : null}
        <dl className="dj-dl">
          {sheet.voice ? (
            <>
              <dt>Voz</dt>
              <dd>
                <Hl text={sheet.voice} />
              </dd>
            </>
          ) : null}
          {sheet.mannerisms ? (
            <>
              <dt>Trejeito</dt>
              <dd>
                <Hl text={sheet.mannerisms} />
              </dd>
            </>
          ) : null}
          {sheet.never_would ? (
            <>
              <dt>Nunca faria</dt>
              <dd>
                <Hl text={sheet.never_would} />
              </dd>
            </>
          ) : null}
        </dl>
        {sheet.sample_line ? (
          <p className="dj-quote">
            <Hl text={sheet.sample_line} />
          </p>
        ) : null}
      </>
    );
  }
  if (block === "motivacoes") {
    return (
      <dl className="dj-dl">
        <dt>Quer</dt>
        <dd>{sheet.wants ? <Hl text={sheet.wants} /> : <span className="dj-none">Nada registrado.</span>}</dd>
        <dt>Teme</dt>
        <dd>{sheet.fears ? <Hl text={sheet.fears} /> : <span className="dj-none">Nada registrado.</span>}</dd>
      </dl>
    );
  }
  return sheet.secret ? (
    <p className="kn-t">
      <Hl text={sheet.secret} />
    </p>
  ) : (
    <p className="dj-none">Nada escondido aqui.</p>
  );
}

function Section({ title, children, extra }: { title: string; children: ReactNode; extra?: ReactNode }) {
  return (
    <section className="dj-sec" aria-label={title}>
      {extra ? (
        <div className="dj-bh">
          <h4 className="dj-st">{title}</h4>
          {extra}
        </div>
      ) : (
        <h4 className="dj-st">{title}</h4>
      )}
      {children}
    </section>
  );
}

function FoundBlock({ sheet, block }: { sheet: NpcSheet; block: NpcBlock }) {
  const { since } = useDiary();
  const found = sheet.discovered.find((d) => d.block === block);
  if (!found) return null;
  return (
    <Section
      title={BLOCK_TITLE[block]}
      extra={
        <>
          {isNewSince(found.created_at, since) ? <NewMark /> : null}
          <span className="dj-stamp">{found.scene_number != null ? `descoberto na Cena ${found.scene_number}` : "descoberto"}</span>
        </>
      }
    >
      <BlockBody sheet={sheet} block={block} />
    </Section>
  );
}

function NpcNotes({ sheet, notes }: { sheet: NpcSheet; notes: DiaryNote[] }) {
  const { namer, notes: api, announce } = useDiary();
  const [draft, setDraft] = useState("");
  const mine = notes.filter((n) => n.npc_id === sheet.id).sort((a, b) => b.id - a.id);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text) {
      announce("Escreva algo antes de salvar");
      return;
    }
    if (await api.create(text, sheet.id)) setDraft("");
  };
  return (
    <Section title="Suas anotações">
      {mine.length ? (
        <ul className="dj-notes" aria-label={`Suas anotações sobre ${namer.a11y(sheet)}`}>
          {mine.map((n) => (
            <NoteItem key={n.id} note={n} showAbout={false} />
          ))}
        </ul>
      ) : null}
      <form className="dj-qn" onSubmit={(e) => void submit(e)}>
        <textarea
          rows={2}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={`Anotar sobre ${namer.withArticle(sheet)}…`}
          aria-label={`Nova anotação sobre ${namer.a11y(sheet)}`}
          maxLength={2000}
        />
        <DjButton type="submit" disabled={api.busy}>
          Anotar
        </DjButton>
      </form>
    </Section>
  );
}

export interface NpcSheetViewProps {
  sheet: NpcSheet;
  notes: DiaryNote[];
  onAskPeek: (block: NpcBlock) => void;
  onHide: (block: NpcBlock) => void;
  peekBusy: boolean;
  peekError: string | null;
  onSeeAll: () => void;
}

/**
 * Ficha do NPC numa página só (item 2.9): cabeçalho, Em poucas linhas, o que a personagem sabe, os
 * blocos descobertos, o que o NPC sabe e lembra, as páginas em branco no fim (com o espiar), as
 * anotações e a linha da ficha de regras. O nome não descoberto nunca aparece (o serviço não o envia).
 */
export function NpcSheetView({ sheet, notes, onAskPeek, onHide, peekBusy, peekError, onSeeAll }: NpcSheetViewProps) {
  const { characterName, namer, titles } = useDiary();
  const known = namer.known(sheet);
  const found = new Set(sheet.discovered.map((d) => d.block));
  const missing = NPC_BLOCKS.filter((b) => !found.has(b));
  const first = sceneText(sheet.origin_scene_number, sheet.origin_scene_id, titles);
  const last = sceneText(sheet.last_seen_scene_number, sheet.last_seen_scene_id, titles);
  const p = sheet.presence;
  // Como no protótipo: "De pé, atrás do balcão; resmungão; segura um pano úmido."
  const where = p ? [p.posture ? capitalize(p.posture) : "", p.position].filter(Boolean).join(", ") : "";
  const nowParts = p ? [where ? capitalize(where) : "", p.mood, p.holding ? `segura ${p.holding}` : ""].filter(Boolean) : [];
  const now = sheet.in_scene
    ? nowParts.length
      ? `${nowParts.join("; ")}.`
      : "Nesta Cena."
    : last
      ? `${capitalize(seen(sheet.article))} por último na ${last}.`
      : "Fora da Cena.";
  const roleLine = [sheet.role || null, first ? `${seen(sheet.article)} pela primeira vez na ${first}` : null].filter(Boolean).join(" · ");
  const nameScene = sheet.name_found?.scene_number;

  return (
    <>
      <header className="dj-dh">
        <h3
          className="dj-dname"
          id={SHEET_HEADING_ID}
          tabIndex={-1}
          {...(known ? {} : { "aria-label": `${namer.alias(sheet)}, nome desconhecido` })}
        >
          {known ? namer.label(sheet) : <span className="alias">{namer.alias(sheet)}</span>}
        </h3>
        <p className="dj-drole">
          {known ? null : (
            <>
              <span className="dj-unkhint">nome ainda não conhecido</span>
              {roleLine ? " · " : ""}
            </>
          )}
          {roleLine}
        </p>
        <p className="dj-chips">
          {sheet.in_scene ? (
            <span className="dj-chip dj-chip--here">
              <b>Nesta Cena</b>
            </span>
          ) : (
            <span className="dj-chip">Fora da Cena</span>
          )}
          <span className="dj-chip">
            Atitude com você: <b>{attitudeText(sheet.attitude)}</b>
          </span>
          {known && sheet.name_new ? <span className="dj-new">nome novo{nameScene != null ? ` · Cena ${nameScene}` : ""}</span> : null}
          {sheet.little_known ? <span className="dj-chip dj-chip--dash">{sheet.article === "a" ? "Pouco conhecida" : "Pouco conhecido"}</span> : null}
        </p>
      </header>

      <Section title="Em poucas linhas">
        <dl className="dj-dl">
          {sheet.descriptor ? (
            <>
              <dt>Primeira impressão</dt>
              <dd>
                <Hl text={`${capitalize(sheet.descriptor)}.`} />
                {sheet.origin_scene_number != null ? <span className="dj-scn"> Cena {sheet.origin_scene_number}</span> : null}
              </dd>
            </>
          ) : null}
          <dt>Aparência</dt>
          <dd>{sheet.appearance ? <Hl text={sheet.appearance} /> : <span className="dj-none">Ainda não descrita.</span>}</dd>
          <dt>Costuma estar</dt>
          <dd>{sheet.home_place_name ? <Hl text={sheet.home_place_name} /> : <span className="dj-none">Não se sabe.</span>}</dd>
          <dt>Agora</dt>
          <dd>
            {now}
            {sheet.in_scene && nowParts.length ? <span className="dj-scn"> Estado da Cena</span> : null}
          </dd>
          {known && sheet.alias ? (
            <>
              <dt>Antes do nome</dt>
              <dd>{sheet.alias.toLowerCase()}</dd>
            </>
          ) : null}
        </dl>
      </Section>

      <Section title={`O que ${characterName} sabe ${namer.of(sheet)}`}>
        {sheet.knowledge.length ? (
          <>
            <ul className="kn-list">
              {sheet.knowledge.map((k) => (
                <KnowledgeRow key={k.id} item={k} skipId={sheet.id} scope={`ficha-${sheet.id}`} />
              ))}
            </ul>
            <DjButton variant="link" onClick={onSeeAll}>
              Ver em O que sei
            </DjButton>
          </>
        ) : (
          <p className="dj-none">Nada registrado além da primeira impressão.</p>
        )}
      </Section>

      <FoundBlock sheet={sheet} block="personalidade" />
      <FoundBlock sheet={sheet} block="motivacoes" />

      <Section title="O que sabe e lembra">
        {sheet.memories.length ? (
          <ul className="kn-list">
            {sheet.memories.map((m) => {
              const scene = sceneText(m.scene_number, m.scene_id, titles);
              return (
                <li key={m.id} className={`kn kn-${m.confidence === "viu" ? "viu" : m.confidence === "ouviu dizer" ? "ouviu" : "suspeita"}`}>
                  <OriginTag origin={m.confidence} />
                  <div>
                    <p className="kn-t">
                      <Hl text={m.text} />
                    </p>
                    {scene ? (
                      <p className="kn-m">
                        <span>{scene}</span>
                      </p>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="dj-none">Nada registrado ainda.</p>
        )}
      </Section>

      <FoundBlock sheet={sheet} block="segredo" />

      {missing.length ? (
        <Section title="Páginas em branco">
          <p className="dj-gap-t">
            O que {characterName} ainda não descobriu. Cada página se preenche quando a história mostrar; espiar é spoiler e pede
            confirmação.
          </p>
          {peekError ? (
            <p className="dj-error" role="alert">
              Não foi possível mudar o que aparece: {peekError}
            </p>
          ) : null}
          <ul className="dj-gaps">
            {missing.map((b) => {
              const open = sheet.peeked.includes(b);
              const label = open ? `Esconder ${BLOCK_WHAT[b]} de novo` : `Espiar ${BLOCK_WHAT[b]} (spoiler)`;
              return (
                <li key={b} className={`dj-gap${open ? " dj-gap--open" : ""}`} aria-label={BLOCK_TITLE[b]}>
                  <div className="dj-gap-h">
                    <b>{BLOCK_TITLE[b]}</b>
                    <button
                      type="button"
                      className="dj-eye tip-end"
                      data-peek={b}
                      aria-label={`${label}: ${namer.a11y(sheet)}`}
                      data-tip={label}
                      aria-busy={peekBusy || undefined}
                      onClick={() => {
                        if (peekBusy) return;
                        if (open) onHide(b);
                        else onAskPeek(b);
                      }}
                    >
                      <PixelIcon name={open ? "eye-off" : "eye"} />
                    </button>
                  </div>
                  {open ? (
                    <div className="dj-spoil">
                      <small>Espiado: spoiler. {characterName} não sabe disto, e nada muda na história.</small>
                      <BlockBody sheet={sheet} block={b} />
                    </div>
                  ) : (
                    <p className="dj-gap-t">{GAP_HINT[b]}</p>
                  )}
                </li>
              );
            })}
          </ul>
        </Section>
      ) : null}

      <NpcNotes sheet={sheet} notes={notes} />

      <p className="dj-foot">
        Ficha de regras: ainda não definida (vem da fatia 3 do Astra). O Aduran vê a ficha inteira; o Narrador da Cena recebe só
        as fichas de quem está presente.
      </p>
    </>
  );
}
