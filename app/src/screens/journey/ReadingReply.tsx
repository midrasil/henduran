import { forwardRef, useEffect, useRef, useState, type ReactNode } from "react";

import { PixelIcon } from "../../ui";
import type { Segment } from "./messageMarkup";
import { readingParagraphs, typingDuration, visibleLength, voiceWho, type ReadingParagraph, type ReadingSegment } from "./messageSegments";
import type { SceneReading } from "./useSceneReading";

/** Intervalo de cada passo da escrita letra a letra. */
const TICK = 24;

function Run({ run, text }: { run: Segment; text: string }) {
  if (run.kind === "narracao") return <>{text}</>;
  return <em className={run.kind === "fala" ? "msg__fala" : "msg__acao"}>{text}</em>;
}

/**
 * Parágrafos de um trecho. Com `limit`, mostra só os primeiros `limit` caracteres visíveis (o
 * rótulo de quem fala não conta), com o cursor depois do último; os parágrafos ainda vazios não
 * aparecem. Só elementos React: o texto nunca é interpretado como HTML.
 */
function Paragraphs({ paragraphs, limit }: { paragraphs: ReadingParagraph[]; limit?: number }) {
  let left = limit ?? Number.POSITIVE_INFINITY;
  const shown = paragraphs.map((p) => {
    const length = p.runs.reduce((s, r) => s + r.text.length, 0);
    const n = Math.max(0, Math.min(length, left));
    left -= length;
    return n;
  });
  let cursor = -1;
  if (limit !== undefined) shown.forEach((n, j) => (n > 0 || j === 0) && (cursor = j));
  return (
    <>
      {paragraphs.map((p, j) => {
        if (limit !== undefined && j > 0 && shown[j] === 0) return null;
        let rest = shown[j]!;
        const plain = limit === undefined && p.runs.length === 1 && p.runs[0]!.kind === "narracao";
        return (
          <p key={j} className={p.label ? "reading__dlg" : undefined}>
            {p.label ? (
              <span className="reading__spk">
                {p.label}
                <span className="visually-hidden">:</span>
              </span>
            ) : null}
            {plain
              ? p.runs[0]!.text
              : p.runs.map((r, k) => {
                  const text = r.text.slice(0, Math.max(0, rest));
                  rest -= r.text.length;
                  return text ? <Run key={k} run={r} text={text} /> : null;
                })}
            {j === cursor ? (
              <span className="reading__cursor" aria-hidden="true">
                ▍
              </span>
            ) : null}
          </p>
        );
      })}
    </>
  );
}

/** Texto inteiro do trecho, para o leitor de tela enquanto o visual é escrito. */
const plainText = (paragraphs: ReadingParagraph[]) =>
  paragraphs.map((p) => `${p.label ? `${p.label}: ` : ""}${p.runs.map((r) => r.text).join("")}`);

/** Trecho sendo "escrito" letra a letra; o progresso fica fora do DOM e continua entre redesenhos. */
function TypingParagraphs({
  paragraphs,
  progressKey,
  progress,
  onDone,
  onTick,
}: {
  paragraphs: ReadingParagraph[];
  progressKey: string;
  progress: SceneReading["progress"];
  onDone: () => void;
  onTick?: () => void;
}) {
  const total = visibleLength(paragraphs);
  const start = () => (progress.current?.key === progressKey ? progress.current.pos : 0);
  const [pos, setPos] = useState(start);
  const done = useRef(onDone);
  done.current = onDone;
  const tick = useRef(onTick);
  tick.current = onTick;

  useEffect(() => {
    let at = start();
    if (at >= total) {
      done.current();
      return;
    }
    const step = Math.max(1, Math.ceil(total / (typingDuration(total) / TICK)));
    const timer = setInterval(() => {
      at = Math.min(total, at + step);
      progress.current = { key: progressKey, pos: at };
      setPos(at);
      tick.current?.();
      if (at >= total) {
        clearInterval(timer);
        done.current();
      }
    }, TICK);
    return () => clearInterval(timer);
  }, [progressKey, total]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <>
      <div aria-hidden="true">
        <Paragraphs paragraphs={paragraphs} limit={pos} />
      </div>
      <div className="visually-hidden">
        {plainText(paragraphs).map((t, j) => (
          <p key={j}>{t}</p>
        ))}
      </div>
    </>
  );
}

function SegmentBlock({ segment, children, typing }: { segment: ReadingSegment; children: ReactNode; typing: boolean }) {
  const voice = segment.voice.kind === "narrador" ? "narrador" : "voz";
  return (
    <div className={`reading__seg reading__seg--${voice}${typing ? " reading__seg--typing" : ""}`} aria-live="off">
      {children}
    </div>
  );
}

/** Trechos já revelados da resposta lida. */
export function ReadingSegments({ reading, onTick }: { reading: SceneReading; onTick?: () => void }) {
  return (
    <>
      {reading.segments.slice(0, reading.revealed).map((segment, k) => {
        const paragraphs = readingParagraphs(segment);
        const typing = reading.typing === k && reading.typingKey !== null;
        return (
          <SegmentBlock key={k} segment={segment} typing={typing}>
            {typing ? (
              <TypingParagraphs
                key={reading.typingKey}
                paragraphs={paragraphs}
                progressKey={reading.typingKey!}
                progress={reading.progress}
                onDone={reading.onTyped}
                {...(onTick ? { onTick } : {})}
              />
            ) : (
              <Paragraphs paragraphs={paragraphs} />
            )}
          </SegmentBlock>
        );
      })}
    </>
  );
}

/** Antes do primeiro trecho: a pena de pixel escrevendo, sem rótulo nem texto. */
export function ReadingQuill() {
  return (
    <span className="reading-quill" aria-hidden="true">
      <span className="reading-quill__ink" />
      <span className="reading-quill__pen">
        <PixelIcon name="quill" size={32} />
      </span>
    </span>
  );
}

/**
 * Botão Continuar (no meio do chat, entre traços pontilhados) e, abaixo, Mostrar tudo (só com mais
 * de um trecho pronto ainda não revelado). Sem contador nem marcas de progresso; quem fala a seguir
 * fica só no nome acessível. Sem trecho pronto, o botão fica indisponível (`aria-disabled`, para não
 * perder o foco) e habilita sozinho.
 */
export const ReadingBar = forwardRef<HTMLButtonElement, { reading: SceneReading }>(function ReadingBar({ reading }, ref) {
  const typing = reading.typing !== null;
  const can = typing || reading.revealed < reading.ready;
  const next = reading.segments[reading.revealed];
  const label = typing
    ? "Continuar: mostrar o trecho inteiro"
    : can && next
      ? `Continuar: mostrar o próximo trecho. A seguir: ${voiceWho(next.voice)}`
      : "Continuar (o próximo trecho ainda não está pronto)";
  return (
    <div className="reading" role="group" aria-label="Leitura da resposta por trechos">
      <button
        ref={ref}
        type="button"
        className="reading__next"
        aria-label={label}
        aria-disabled={can ? undefined : true}
        title={can ? undefined : "O próximo trecho ainda não está pronto"}
        onClick={can ? reading.onNext : undefined}
      >
        <span className="reading__ico" aria-hidden="true">
          <PixelIcon name="next" />
        </span>
        <b>Continuar</b>
      </button>
      {reading.ready - reading.revealed > 1 ? (
        <button type="button" className="reading__all" data-tip="Mostrar o que já está escrito, de uma vez" onClick={reading.onAll}>
          Mostrar tudo
        </button>
      ) : null}
    </div>
  );
});
