import { createContext, useContext } from "react";

import type { NpcCard, NpcSheet } from "../../../api/diary";
import type { Namer } from "./diaryText";

/** Anotações: edição em linha e confirmação de apagar ficam no Diário, para o Esc em camadas. */
export interface NotesApi {
  editing: number | null;
  confirming: number | null;
  busy: boolean;
  error: string | null;
  startEdit: (id: number) => void;
  cancelEdit: () => void;
  save: (id: number, text: string) => Promise<boolean>;
  askDelete: (id: number) => void;
  cancelDelete: () => void;
  remove: (id: number) => Promise<void>;
  create: (text: string, npcId: number | null) => Promise<boolean>;
}

export interface DiaryContextValue {
  characterName: string;
  namer: Namer;
  /** Títulos das Cenas por id ("A carta da garça"). */
  titles: ReadonlyMap<number, string>;
  /** Termo da busca em curso (para o destaque), ou vazio. */
  query: string;
  /** Abertura anterior do Diário: o que entrou depois é "novo". `undefined` = desconhecida. */
  since: string | null | undefined;
  cards: readonly NpcCard[];
  /** Fichas já lidas (a presença "Nesta Cena: atrás do balcão" vem delas). */
  sheets: Readonly<Record<number, NpcSheet>>;
  /** Abre a ficha do NPC em Conhecidos; `returnTo` é o seletor do item que volta a receber o foco. */
  openNpc: (id: number, returnTo?: string) => void;
  announce: (text: string) => void;
  notes: NotesApi;
}

export const DiaryContext = createContext<DiaryContextValue | null>(null);

export function useDiary(): DiaryContextValue {
  const value = useContext(DiaryContext);
  if (!value) throw new Error("useDiary fora do Diário");
  return value;
}

/** Entrou depois da abertura anterior do Diário (sem abertura anterior, tudo é novo). */
export const isNewSince = (createdAt: string | null | undefined, since: string | null | undefined) =>
  since !== undefined && !!createdAt && (since === null || createdAt > since);
