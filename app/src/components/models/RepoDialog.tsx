import { useCallback, useEffect, useId, useRef, useState, type ReactNode, type RefObject } from "react";

import type { BackendInfo } from "../../api/backend";
import { formatBytes } from "../../api/engine";
import { fetchRepoFiles, licenseLabel, startDownload, type DownloadItem, type HubFile, type HubRepo } from "../../api/hub";
import { Badge, Button, Dialog, ListCard, PixelIcon } from "../../ui";
import { FitBadge } from "../FitBadge";
import { describe, qualityNote, RECOMMENDED_QUANT } from "./modelsText";

export const RESTRICTED_TEXT = "Exige login no Hugging Face; ainda não suportado. Escolha outro repositório.";

export interface RepoDialogProps {
  info: BackendInfo;
  /** Repositório aberto (`autor/nome`) ou `null` com o diálogo fechado. */
  repoId: string | null;
  /** Muda quando um download termina, para atualizar "Você já tem" no repositório aberto. */
  refreshToken: number;
  onClose: () => void;
  /** "Ver em Downloads" de um arquivo que você já tem. */
  onShowLibrary: () => void;
  onDownloadStarted: (item: DownloadItem) => void;
  /** Para onde o foco volta se a linha que abriu o diálogo sumiu. */
  returnFocusRef?: RefObject<HTMLElement | null>;
}

type RepoState = { kind: "loading" } | { kind: "done"; repo: HubRepo } | { kind: "error"; message: string };

/**
 * Diálogo com os arquivos (quantizações) de um repositório do Hugging Face: tamanho, se cabe, nota
 * de qualidade e Recomendado; **Baixar** pede confirmação com SHA-256, licença e espaço livre.
 */
export function RepoDialog({ info, repoId, refreshToken, onClose, onShowLibrary, onDownloadStarted, returnFocusRef }: RepoDialogProps) {
  const ids = useId();
  const [state, setState] = useState<RepoState>({ kind: "loading" });
  const [asking, setAsking] = useState<HubFile | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);

  const load = useCallback(
    async (id: string, quiet = false) => {
      if (!quiet) setState({ kind: "loading" });
      try {
        const repo = await fetchRepoFiles(info, id);
        setState({ kind: "done", repo });
      } catch (err) {
        if (!quiet) setState({ kind: "error", message: describe(err) });
      }
    },
    [info],
  );

  useEffect(() => {
    setAsking(null);
    setError(null);
    if (repoId) void load(repoId);
  }, [repoId, load]);

  useEffect(() => {
    if (refreshToken > 0 && repoId && state.kind === "done") void load(repoId, true);
    // Só reage ao fim de um download.
  }, [refreshToken]); // eslint-disable-line react-hooks/exhaustive-deps

  const repo = state.kind === "done" ? state.repo : null;
  const free = repo?.free_bytes ?? null;
  const noRoom = asking !== null && free !== null && asking.size_bytes > free;

  const download = async (data: HubRepo, file: HubFile) => {
    setStarting(true);
    setError(null);
    try {
      const item = await startDownload(info, data.id, file.file);
      setAsking(null);
      onDownloadStarted(item);
    } catch (err) {
      setError(describe(err));
    } finally {
      setStarting(false);
    }
  };

  let body: ReactNode = null;
  if (state.kind === "loading") body = <p>Carregando os arquivos…</p>;
  else if (state.kind === "error")
    body = (
      <p className="callout callout--danger" role="alert">
        Não foi possível abrir o repositório: {state.message}
      </p>
    );
  else if (repo) {
    body = (
      <>
        <p className="mdl-note">
          Licença: <strong>{licenseLabel(repo.license, repo.license_name)}</strong>. Confira a licença antes de usar o
          modelo. Espaço livre na pasta de modelos: {free === null ? "desconhecido" : formatBytes(free)}.
        </p>
        {!repo.license ? (
          <p className="mdl-note mdl-note--warn">
            <PixelIcon name="warning" /> Sem licença informada: confira antes de usar.
          </p>
        ) : null}
        {repo.restricted ? (
          <p className="callout callout--warn" role="alert">
            Repositório restrito. {RESTRICTED_TEXT}
          </p>
        ) : null}
        {repo.files.length === 0 ? (
          <p>Este repositório não tem arquivos .gguf que o Henduran possa baixar.</p>
        ) : (
          <ul className="card-list mdl-dlg-list" aria-label={`Arquivos de ${repo.id}`}>
            {repo.files.map((file) => {
              const nameId = `${ids}-f-${file.file}`;
              const note = qualityNote(file.quant);
              return (
                <ListCard
                  key={file.file}
                  title={file.quant ?? file.name}
                  titleId={nameId}
                  tags={
                    <>
                      {file.quant?.toUpperCase() === RECOMMENDED_QUANT ? (
                        <Badge tone="info" icon={<PixelIcon name="star" />}>
                          Recomendado
                        </Badge>
                      ) : null}
                      {file.installed ? <Badge tone="accent">Você já tem</Badge> : null}
                      <FitBadge fit={file.fit} />
                    </>
                  }
                  meta={
                    <>
                      {file.name} · {formatBytes(file.size_bytes)}
                      {file.parts.length > 1 ? ` · ${file.parts.length} partes` : ""}
                    </>
                  }
                  actions={
                    file.installed ? (
                      <Button size="sm" aria-describedby={nameId} onClick={onShowLibrary}>
                        Ver em Downloads
                      </Button>
                    ) : (
                      <Button
                        size="sm"
                        variant="primary"
                        aria-describedby={nameId}
                        disabled={repo.restricted || !file.complete}
                        onClick={() => {
                          setError(null);
                          setAsking(file);
                        }}
                      >
                        Baixar
                      </Button>
                    )
                  }
                >
                  {note ? <p className="mdl-note">{note}</p> : null}
                  {!file.installed ? (
                    <p className="hint">{file.verifiable ? "Verificação SHA-256 disponível." : "Sem SHA-256 publicado."}</p>
                  ) : null}
                  {!file.complete ? <p className="text-danger">Faltam partes deste modelo no repositório.</p> : null}
                </ListCard>
              );
            })}
          </ul>
        )}
      </>
    );
  }

  return (
    <>
      <Dialog
        open={repoId !== null}
        size="wide"
        title={repoId ?? ""}
        onClose={onClose}
        dismissible={!starting}
        {...(returnFocusRef ? { returnFocusRef } : {})}
        actions={<Button onClick={onClose}>Fechar</Button>}
      >
        {body}
      </Dialog>

      <Dialog
        open={asking !== null && repo !== null}
        title={`Baixar ${asking?.quant ?? asking?.name ?? ""}?`}
        onClose={() => {
          if (!starting) setAsking(null);
        }}
        dismissible={!starting}
        initialFocusRef={cancelRef}
        actions={
          <>
            <Button ref={cancelRef} disabled={starting} onClick={() => setAsking(null)}>
              Cancelar
            </Button>
            <Button variant="primary" loading={starting} disabled={noRoom} onClick={() => asking && repo && void download(repo, asking)}>
              Baixar
            </Button>
          </>
        }
      >
        {asking && repo ? (
          <div className="mdl-confirm">
            <p>
              {asking.name} ({formatBytes(asking.size_bytes)}
              {asking.parts.length > 1 ? `, ${asking.parts.length} partes` : ""}) de huggingface.co, repositório {repo.id}.
            </p>
            <p>
              Licença: <strong>{licenseLabel(repo.license, repo.license_name)}</strong>
              {repo.license ? "" : " (sem licença informada: confira antes de usar)"}.
            </p>
            <p>Espaço livre na pasta de modelos: {free === null ? "desconhecido" : formatBytes(free)}.</p>
            {noRoom ? (
              <p className="callout callout--danger" role="alert">
                Não há espaço livre suficiente para este arquivo.
              </p>
            ) : null}
            {asking.verifiable ? (
              <>
                <p>A integridade será conferida pelo SHA-256 publicado:</p>
                <ul className="mdl-hashes">
                  {asking.parts.map((part) => (
                    <li key={part.path}>
                      <code className="path">{part.sha256}</code>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <p className="callout callout--warn">
                O Hugging Face não publicou o SHA-256 deste arquivo; a integridade não poderá ser verificada.
              </p>
            )}
            {error ? (
              <p className="callout callout--danger" role="alert">
                Erro: {error}
              </p>
            ) : null}
          </div>
        ) : null}
      </Dialog>
    </>
  );
}
