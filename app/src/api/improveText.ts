/**
 * Melhorar texto do campo de escrita do chat (`POST /narrator/improve`;
 * docs/ui-ux/09-tela-da-jornada.md, item 2.10).
 *
 * Resposta em SSE (`start` e `done` com `result: {text}`, ou `error`), lida pelo mesmo parser
 * das rotas do Narrador; abortar `signal` fecha a conexão e cancela no serviço. O serviço
 * **não grava nada** (nem mensagem, nem histórico, nem contexto da Cena): quem aplica o texto
 * no campo é a interface, com Desfazer, e ela nunca envia sozinha.
 */
import type { BackendInfo } from "./backend";
import { streamNarration } from "./journeyScreen";

/** O texto melhorado, ou `null` se o pedido foi cancelado. */
export async function requestImprovedText(info: BackendInfo, text: string, signal?: AbortSignal): Promise<string | null> {
  const done = await streamNarration(info, "/narrator/improve", { text }, {}, signal);
  if (done.reason === "cancelled") return null;
  const result = (done as unknown as { result?: { text?: unknown } }).result;
  if (typeof result?.text !== "string" || !result.text.trim()) throw new Error("O Narrador não devolveu um texto.");
  return result.text;
}
