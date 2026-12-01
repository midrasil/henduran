import { Fragment, useCallback, useEffect, useRef, type ReactNode, type Ref } from "react";

import { PixelIcon, type PixelIconName } from "../../ui";
import { parseMarkup, splitParagraphs, type MarkupRole, type Segment } from "./messageMarkup";
import { ReadingBar, ReadingQuill, ReadingSegments } from "./ReadingReply";
import type { SceneReading } from "./useSceneReading";

export interface ViewMessage {
  key: string;
  /** Id gravado (nulo nas que ainda estão chegando). */
  id: number | null;
  role: "narrador" | "jogador";
  content: string;
  /** Resposta interrompida (`cancelada`). */
  interrupted: boolean;
  /** Recebendo o texto agora. */
  streaming: boolean;
}

export interface MessageListProps {
  messages: ViewMessage[];
  /** Quem fala pelo Narrador: "Narrador" na Cena, "Aduran" na margem. */
  narratorName: string;
  playerName: string;
  /** Letra capitular na primeira narração (página da Cena). */
  capital?: boolean;
  /** Marcas de fala e ação (só no chat da Cena); sem elas, o texto aparece como foi escrito. */
  formatting?: boolean;
  /** Cena encerrada: só copiar. */
  readonly?: boolean;
  /** Há uma geração em curso (regenerar e continuar ficam indisponíveis). */
  busy?: boolean;
  onCopy: (text: string) => void;
  onRegenerate?: () => void;
  onContinue?: () => void;
  /** Conteúdo depois das mensagens (cartão de proposta, resumo). */
  footer?: ReactNode;
  empty?: ReactNode;
  label: string;
  /**
   * Leitura por trechos da resposta mais recente do Narrador (só na Cena aberta, item 2.12): a
   * mensagem com `reading.messageKey` mostra os trechos revelados e o botão Continuar.
   */
  reading?: SceneReading | null;
  /** Botão Continuar da leitura por trechos (o foco fica nele depois de revelar). */
  readingNextRef?: Ref<HTMLButtonElement>;
  /** Conteúdo logo abaixo de uma mensagem (a linha de descoberta de nome, item 2.9). */
  after?: (message: ViewMessage) => ReactNode;
}

function SegmentText({ segment }: { segment: Segment }) {
  if (segment.kind === "narracao") return <>{segment.text}</>;
  return <em className={segment.kind === "fala" ? "msg__fala" : "msg__acao"}>{segment.text}</em>;
}

/**
 * Texto com as marcas do chat (`"fala"`, `*ação*`) em parágrafos: a fala com travessão e a ação
 * em itálico; sem marca, narração (ou ação, nas mensagens do jogador). Só elementos React: o
 * texto do modelo nunca é interpretado como HTML.
 */
export function MarkedText({ text, role }: { text: string; role: MarkupRole }) {
  return (
    <>
      {parseMarkup(text, role).map((segments, j) => (
        <p key={j}>
          {segments.length === 1 && segments[0]!.kind === "narracao"
            ? segments[0]!.text
            : segments.map((s, k) => <SegmentText key={k} segment={s} />)}
        </p>
      ))}
    </>
  );
}

function ActionButton({ icon, label, onClick }: { icon: PixelIconName; label: string; onClick: () => void }) {
  return (
    <button type="button" className="msg__action" aria-label={label} data-tip={label} onClick={onClick}>
      <PixelIcon name={icon} />
    </button>
  );
}

/**
 * Mensagens do chat da Jornada. As ações (copiar, regenerar a última resposta
 * do Narrador, continuar a interrompida) só aparecem ao passar o mouse ou com
 * foco do teclado. A lista não é anunciada palavra por palavra (`aria-live="off"`).
 */
export function MessageList({
  messages,
  narratorName,
  playerName,
  capital = false,
  formatting = true,
  readonly = false,
  busy = false,
  onCopy,
  onRegenerate,
  onContinue,
  footer,
  empty,
  label,
  reading = null,
  readingNextRef,
  after,
}: MessageListProps) {
  const logRef = useRef<HTMLDivElement>(null);
  const last = messages[messages.length - 1];
  const lastText = last?.content.length ?? 0;

  const toBottom = useCallback(() => {
    const log = logRef.current;
    if (log && typeof log.scrollTo === "function") log.scrollTo({ top: log.scrollHeight });
  }, []);

  // Mantém a última mensagem visível enquanto o texto chega (e a cada trecho revelado).
  useEffect(toBottom, [toBottom, messages.length, lastText, footer, reading?.revealed, reading?.loading, reading?.pending]);

  const firstNarrator = messages.findIndex((m) => m.role === "narrador");

  return (
    <div ref={logRef} className="msgs" role="log" aria-live="off" aria-label={label} aria-busy={busy} tabIndex={0}>
      {messages.length === 0 && empty ? <div className="msgs__empty">{empty}</div> : null}
      {messages.map((m, i) => {
        const isLast = i === messages.length - 1;
        const narrator = m.role === "narrador";
        const canRedo = !readonly && !busy && narrator && isLast && m.id !== null;
        const read = reading && narrator && reading.messageKey === m.key && (reading.loading || reading.segments.length > 0) ? reading : null;
        if (read?.loading) {
          return (
            <article key={m.key} className="msg msg--narrator msg--writing" role="status" aria-label="O Narrador está escrevendo">
              <ReadingQuill />
            </article>
          );
        }
        return (
          <Fragment key={m.key}>
            <article
              className={[
                "msg",
                narrator ? "msg--narrator" : "msg--player",
                capital && i === firstNarrator ? "msg--first" : "",
                m.interrupted ? "msg--cut" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              aria-label={`${narrator ? narratorName : playerName}`}
            >
              {!m.streaming ? (
                <div className="msg__actions" role="group" aria-label="Ações da mensagem">
                  <ActionButton icon="copy" label="Copiar" onClick={() => onCopy(m.content)} />
                  {canRedo && onRegenerate ? <ActionButton icon="regen" label="Regenerar" onClick={onRegenerate} /> : null}
                  {canRedo && m.interrupted && onContinue ? <ActionButton icon="resume" label="Continuar" onClick={onContinue} /> : null}
                </div>
              ) : null}
              <div className="msg__who">{narrator ? narratorName : playerName}</div>
              <div className={`msg__body${m.streaming && !read ? " msg__body--typing" : ""}${read ? " msg__body--reading" : ""}`}>
                {read ? (
                  <ReadingSegments reading={read} onTick={toBottom} />
                ) : formatting ? (
                  <MarkedText text={m.content} role={m.role} />
                ) : (
                  splitParagraphs(m.content).map((p, j) => <p key={j}>{p}</p>)
                )}
              </div>
              {read?.pending ? <ReadingBar ref={readingNextRef} reading={read} /> : null}
              {m.interrupted ? <p className="msg__note">Resposta interrompida.</p> : null}
            </article>
            {after?.(m)}
          </Fragment>
        );
      })}
      {footer}
    </div>
  );
}
