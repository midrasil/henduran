import { useCallback, useRef, useState } from "react";

import type { JourneyMessage } from "../../api/journeyScreen";
import type { LiveStream } from "../../hooks/useJourneySession";
import { prefersReducedMotion } from "../../ui";
import { splitReading, type ReadingSegment } from "./messageSegments";

/** Respostas novas do Narrador na Cena: são lidas por trechos (regenerar e continuar aparecem como hoje). */
const READ_KINDS = new Set<LiveStream["kind"]>(["send", "opening", "accept"]);

interface ReadingState {
  /** Maior id gravado quando a resposta começou: a resposta lida é a mensagem gravada depois dele. */
  baseId: number;
  /** Trechos revelados pelo jogador (o primeiro aparece sozinho). */
  revealed: number;
  /** Trechos que já terminaram de ser "escritos" na tela. */
  typed: number;
  /** Mostrar tudo: o que está pronto e o que chegar depois aparecem sem pedir clique. */
  all: boolean;
}

/** Progresso da escrita do trecho atual, fora do DOM (continua se a tela for redesenhada). */
export interface TypingProgress {
  key: string;
  pos: number;
}

export interface SceneReading {
  /** Chave da mensagem lida (`live-reply` enquanto chega; `m<id>` depois de gravada). */
  messageKey: string;
  segments: ReadingSegment[];
  ready: number;
  done: boolean;
  revealed: number;
  /** Trecho sendo escrito agora (índice), ou `null`. */
  typing: number | null;
  /** Chave do trecho sendo escrito, para guardar o progresso. */
  typingKey: string | null;
  progress: { current: TypingProgress | null };
  /** Antes do primeiro trecho: só a pena escrevendo. */
  loading: boolean;
  /** Há texto a ler (o campo de escrita fica bloqueado). */
  pending: boolean;
  onNext: () => void;
  onAll: () => void;
  onTyped: () => void;
}

const maxId = (messages: JourneyMessage[]) => messages.reduce((n, m) => Math.max(n, m.id), 0);

/**
 * Leitura por trechos da resposta mais recente do Narrador na Cena aberta (item 2.12). Vale só
 * para a resposta que chega ao vivo (envio, abertura e aceite de proposta); ao enviar a próxima
 * mensagem, regenerar ou continuar, a leitura acaba e o texto volta ao normal. Mensagens antigas,
 * Cenas encerradas e o histórico ao abrir a Jornada aparecem inteiros.
 */
export function useSceneReading(live: LiveStream | null, sceneMessages: JourneyMessage[], allMessages: JourneyMessage[]): SceneReading | null {
  const [state, setState] = useState<ReadingState | null>(null);
  const progress = useRef<TypingProgress | null>(null);

  // Começo de cada resposta (estado derivado do anterior, sem esperar um efeito).
  const signature = live ? `${live.kind}:${live.channel}` : null;
  const [seen, setSeen] = useState<string | null>(null);
  if (signature !== seen) {
    setSeen(signature);
    if (live && live.channel === "cena") {
      progress.current = null;
      setState(READ_KINDS.has(live.kind) ? { baseId: maxId(allMessages), revealed: 0, typed: 0, all: false } : null);
    }
  }

  let target: { key: string; text: string; done: boolean } | null = null;
  if (state && signature === seen) {
    if (live && live.channel === "cena") {
      if (READ_KINDS.has(live.kind)) target = { key: "live-reply", text: live.text, done: false };
    } else {
      const last = sceneMessages[sceneMessages.length - 1];
      if (last && last.role === "narrador" && last.id > state.baseId) target = { key: `m${last.id}`, text: last.content, done: true };
    }
  }

  const split = target ? splitReading(target.text, target.done) : null;
  const ready = split?.ready ?? 0;
  const total = split?.segments.length ?? 0;
  const revealed = !state ? 0 : state.all ? ready : Math.min(Math.max(state.revealed, ready > 0 ? 1 : 0), ready);
  const motion = !prefersReducedMotion();
  const typing = state && motion && !state.all && state.typed < revealed ? revealed - 1 : null;

  const view = useRef({ revealed, ready, typing });
  view.current = { revealed, ready, typing };

  const onNext = useCallback(() => {
    const v = view.current;
    setState((s) => {
      if (!s) return s;
      if (v.typing !== null) return { ...s, revealed: v.revealed, typed: v.revealed };
      if (v.revealed < v.ready) return { ...s, revealed: v.revealed + 1, typed: v.revealed };
      return s;
    });
  }, []);
  const onAll = useCallback(() => setState((s) => (s ? { ...s, all: true } : s)), []);
  const onTyped = useCallback(() => {
    const v = view.current;
    setState((s) => (s ? { ...s, revealed: Math.max(s.revealed, v.revealed), typed: Math.max(s.typed, v.revealed) } : s));
  }, []);

  if (!state || !target || !split) return null;
  const done = target.done;
  return {
    messageKey: target.key,
    segments: split.segments,
    ready,
    done,
    revealed,
    typing,
    typingKey: typing === null ? null : `${state.baseId}:${typing}`,
    progress,
    loading: ready === 0 && !done,
    pending: !done || revealed < total || typing !== null,
    onNext,
    onAll,
    onTyped,
  };
}
