import { canExitApp } from "./backend";

/**
 * Abre o seletor de pasta do Windows (`tauri-plugin-dialog`, permissão `dialog:allow-open`).
 * O diálogo **só devolve o caminho** escolhido: o app não ganha acesso ao sistema de arquivos
 * pelo Tauri (não há `plugin-fs`); quem lê a pasta é o serviço Python.
 *
 * Devolve o caminho, `null` se o jogador cancelou, ou `undefined` fora do Tauri (no navegador do
 * Vite, por exemplo), quando a tela oferece o campo de colar o caminho.
 */
export type FolderPicker = (title: string) => Promise<string | null | undefined>;

export const pickFolder: FolderPicker = async (title) => {
  if (!canExitApp()) return undefined;
  const { open } = await import("@tauri-apps/plugin-dialog");
  const chosen = await open({ directory: true, multiple: false, title });
  return typeof chosen === "string" && chosen ? chosen : null;
};
