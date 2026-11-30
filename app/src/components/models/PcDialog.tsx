import { useCallback, useEffect, useId, useRef, useState, type FormEvent, type RefObject } from "react";

import type { BackendInfo } from "../../api/backend";
import { addFolder, fetchFolders, formatBytes, removeFolder, scanPc, type FoundModel, type ModelFolder } from "../../api/engine";
import { pickFolder as defaultPickFolder, type FolderPicker } from "../../api/folderPicker";
import { Badge, Button, Dialog, ListCard, PixelIcon, TextField } from "../../ui";
import { FitBadge } from "../FitBadge";
import { describe } from "./modelsText";

export interface PcDialogProps {
  open: boolean;
  info: BackendInfo;
  onClose: () => void;
  /** Chamado depois de adicionar ou remover uma pasta (para atualizar a lista de modelos). */
  onChange: () => void;
  /** Copia texto para a área de transferência (o caminho da pasta do Henduran). */
  copyText: (text: string) => Promise<void>;
  /** Seletor de pasta do Windows (injetável nos testes); fora do Tauri devolve `undefined` e a tela pede o caminho colado. */
  pickFolder?: FolderPicker;
  /** Para onde o foco volta ao fechar (o botão Carregar do computador). */
  returnFocusRef?: RefObject<HTMLElement | null>;
}

type ScanState =
  | { kind: "idle" }
  | { kind: "busy" }
  | { kind: "done"; found: FoundModel[]; searched: string[]; truncated: boolean }
  | { kind: "error"; message: string };

/**
 * Diálogo **Carregar do computador** (docs/ui-ux/14-modelos.md, seção 11): procura `.gguf` nas pastas
 * comuns, lista os achados com o caminho e **Adicionar** passa a ler a pasta do modelo, que aparece em
 * Downloads e é usado de onde está (nada é copiado, movido nem apagado). No mesmo diálogo, as pastas
 * lidas (Adicionar pasta…, Remover pasta) e Procurar de novo.
 */
export function PcDialog({ open, info, onClose, onChange, copyText, pickFolder = defaultPickFolder, returnFocusRef }: PcDialogProps) {
  const ids = useId();
  const [folders, setFolders] = useState<ModelFolder[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [path, setPath] = useState("");
  const [addError, setAddError] = useState<string | null>(null);
  const [scan, setScan] = useState<ScanState>({ kind: "idle" });
  const addButton = useRef<HTMLButtonElement>(null);
  const foldersHeading = useRef<HTMLHeadingElement>(null);

  const load = useCallback(async () => {
    try {
      setFolders((await fetchFolders(info)).folders);
    } catch (err) {
      setError(describe(err));
    }
  }, [info]);

  const runScan = useCallback(async () => {
    setScan({ kind: "busy" });
    try {
      const out = await scanPc(info);
      setScan({ kind: "done", ...out });
    } catch (err) {
      setScan({ kind: "error", message: describe(err) });
    }
  }, [info]);

  // Ao abrir: lê as pastas e já procura (como no protótipo aprovado).
  useEffect(() => {
    if (!open) return;
    setError(null);
    setNotice("");
    void load();
    void runScan();
  }, [open, load, runScan]);

  /** Adiciona uma pasta extra; o erro sobe para quem chamou mostrar no lugar certo. */
  const add = async (raw: string) => {
    setBusy(true);
    setError(null);
    try {
      const out = await addFolder(info, raw.trim());
      setFolders(out.folders);
      onChange();
      return out.added.path;
    } finally {
      setBusy(false);
    }
  };

  const submitAdd = async (event: FormEvent) => {
    event.preventDefault();
    if (!path.trim()) {
      setAddError("Digite o caminho completo de uma pasta.");
      return;
    }
    setAddError(null);
    try {
      const added = await add(path);
      setNotice(`Pasta adicionada: ${added}. Os modelos dela aparecem em Downloads.`);
      setPath("");
      setAdding(false);
    } catch (err) {
      setAddError(describe(err));
    }
  };

  const remove = async (folder: string) => {
    setBusy(true);
    setError(null);
    try {
      setFolders((await removeFolder(info, folder)).folders);
      setNotice(`Pasta removida da lista (nenhum arquivo foi apagado): ${folder}`);
      onChange();
      requestAnimationFrame(() => foldersHeading.current?.focus());
    } catch (err) {
      setError(describe(err));
    } finally {
      setBusy(false);
    }
  };

  /** Adicionar pasta…: o seletor do Windows no app; fora do Tauri (ou se ele falhar), o campo de colar. */
  const chooseFolder = async () => {
    setAddError(null);
    setError(null);
    let picked: string | null | undefined;
    try {
      picked = await pickFolder("Escolha a pasta de modelos");
    } catch {
      picked = undefined;
    }
    if (picked === undefined) {
      setAdding(true);
      return;
    }
    if (picked === null) return;
    try {
      const added = await add(picked);
      setNotice(`Pasta adicionada: ${added}. Os modelos dela aparecem em Downloads.`);
    } catch (err) {
      setError(describe(err));
    }
  };

  /** Adicionar um achado: o Henduran passa a ler a pasta dele (o modelo é usado de onde está). */
  const useFound = async (found: FoundModel) => {
    try {
      const added = await add(found.folder);
      setScan((s) => (s.kind === "done" ? { ...s, found: s.found.filter((f) => f.folder !== found.folder) } : s));
      setNotice(`${found.name} foi adicionado a Downloads e é usado de onde está (nada foi copiado). A pasta ${added} passa a ser lida.`);
    } catch (err) {
      setError(describe(err));
    }
  };

  return (
    <>
      <Dialog
        open={open}
        size="wide"
        title="Carregar do computador"
        onClose={() => {
          if (!busy) onClose();
        }}
        dismissible={!busy}
        {...(returnFocusRef ? { returnFocusRef } : {})}
        description={
          <p>
            O Henduran procura arquivos .gguf nas pastas comuns (Downloads, LM Studio, Documentos). Ao adicionar, o modelo
            aparece em Downloads e é usado <b>de onde está</b>: nada é copiado nem movido. O Henduran passa a ler a pasta do
            modelo e nunca apaga nada nela.
          </p>
        }
        actions={
          <>
            <Button ref={addButton} disabled={busy} onClick={() => void chooseFolder()}>
              <PixelIcon name="plus" /> Adicionar pasta…
            </Button>
            <Button disabled={scan.kind === "busy"} onClick={() => void runScan()}>
              Procurar de novo
            </Button>
            <Button variant="primary" disabled={busy} onClick={onClose}>
              Fechar
            </Button>
          </>
        }
      >
        <div className="mdl-pc">
          <p className="mdl-status-line" aria-live="polite" data-testid="scan-status">
            {scan.kind === "busy"
              ? "Procurando arquivos .gguf neste computador…"
              : scan.kind === "done"
                ? scan.found.length
                  ? `${scan.found.length} modelo(s) encontrado(s).`
                  : "Nenhum modelo novo foi encontrado."
                : ""}
          </p>
          {scan.kind === "error" ? (
            <p className="callout callout--danger" role="alert">
              Não foi possível procurar: {scan.message}
            </p>
          ) : null}
          {scan.kind === "done" ? (
            <>
              {scan.found.length ? (
                <ul className="card-list mdl-dlg-list" aria-label="Modelos encontrados">
                  {scan.found.map((found) => {
                    const titleId = `${ids}-found-${found.path}`;
                    return (
                      <ListCard
                        key={found.path}
                        title={found.name}
                        titleId={titleId}
                        tags={<FitBadge fit={found.fit} />}
                        meta={
                          <>
                            {found.quant ?? "quantização desconhecida"} · {formatBytes(found.size_bytes)}
                            {found.parts > 1 ? ` · ${found.parts} partes` : ""}
                          </>
                        }
                        actions={
                          <Button
                            size="sm"
                            variant="primary"
                            aria-describedby={titleId}
                            title={`Passa a ler a pasta ${found.folder}; nada é copiado nem movido`}
                            disabled={busy}
                            onClick={() => void useFound(found)}
                          >
                            Adicionar
                          </Button>
                        }
                      >
                        <p className="mdl-note">
                          <code className="path">{found.path}</code>
                        </p>
                        {!found.complete ? <p className="text-danger">Faltam partes deste modelo.</p> : null}
                      </ListCard>
                    );
                  })}
                </ul>
              ) : null}
              {scan.searched.length ? (
                <p className="hint">
                  Pastas procuradas: {scan.searched.join("; ")}.
                  {scan.truncated ? " A procura parou antes do fim (pastas demais)." : ""}
                </p>
              ) : (
                <p className="hint">Nenhuma das pastas comuns existe neste PC.</p>
              )}
            </>
          ) : null}

          <h3 id={`${ids}-folders`} ref={foldersHeading} tabIndex={-1} className="mdl-pc__title">
            Pastas lidas
          </h3>
          {folders === null ? (
            error ? null : <p className="hint">Carregando as pastas…</p>
          ) : (
            <ul className="card-list mdl-dlg-list" aria-labelledby={`${ids}-folders`}>
              {folders.map((folder) => (
                <ListCard
                  key={folder.path}
                  title={<code className="path">{folder.path}</code>}
                  tags={
                    <>
                      <Badge tone={folder.kind === "app" ? "accent" : "neutral"}>
                        {folder.kind === "app" ? "Pasta do Henduran" : "Pasta extra"}
                      </Badge>
                      {folder.exists ? null : <Badge tone="warn">Não encontrada</Badge>}
                    </>
                  }
                  meta={folder.kind === "app" ? "Os downloads vão para cá." : "O Henduran só lê esta pasta."}
                  actions={
                    folder.kind === "app" ? (
                      <Button
                        size="sm"
                        aria-label={`Copiar o caminho da pasta ${folder.path}`}
                        onClick={() =>
                          void copyText(folder.path).then(
                            () => setNotice("Caminho copiado."),
                            () => setNotice("Não foi possível copiar. Selecione o caminho e copie manualmente."),
                          )
                        }
                      >
                        Copiar caminho
                      </Button>
                    ) : folder.kind === "extra" ? (
                      <Button
                        size="sm"
                        aria-label={`Remover da lista a pasta ${folder.path}`}
                        disabled={busy}
                        onClick={() => void remove(folder.path)}
                      >
                        Remover pasta
                      </Button>
                    ) : null
                  }
                />
              ))}
            </ul>
          )}
          <p className="hint">Remover uma pasta da lista não apaga nada: o Henduran só deixa de lê-la.</p>

          <p className="hint" aria-live="polite">
            {notice}
          </p>
          {error ? (
            <p className="callout callout--danger" role="alert">
              Erro: {error}
            </p>
          ) : null}
        </div>
      </Dialog>

      <Dialog
        open={open && adding}
        title="Adicionar pasta de modelos"
        onClose={() => {
          if (!busy) setAdding(false);
        }}
        dismissible={!busy}
        returnFocusRef={addButton}
        actions={
          <>
            <Button disabled={busy} onClick={() => setAdding(false)}>
              Cancelar
            </Button>
            <Button type="submit" form={`${ids}-add`} variant="primary" loading={busy}>
              Adicionar pasta
            </Button>
          </>
        }
      >
        <form id={`${ids}-add`} onSubmit={(e) => void submitAdd(e)}>
          <TextField
            id={`${ids}-path`}
            label="Caminho completo da pasta"
            type="text"
            value={path}
            maxLength={1024}
            spellCheck={false}
            autoComplete="off"
            placeholder="Por exemplo: D:\Modelos"
            hint="Cole o caminho copiado do Explorador de Arquivos. O Henduran só lê a pasta."
            error={addError ?? undefined}
            onChange={(event) => setPath(event.target.value)}
          />
        </form>
      </Dialog>
    </>
  );
}
