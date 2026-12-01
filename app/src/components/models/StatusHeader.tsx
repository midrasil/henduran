import { useEffect, useId, useRef, useState } from "react";

import type { BackendInfo } from "../../api/backend";
import {
  fetchEngineRelease,
  formatBytes,
  installEngine,
  type EngineRelease,
  type EngineStatus,
  type EngineVariant,
  type HardwareInfo,
  type LocalModel,
} from "../../api/engine";
import { Button, Dialog, ProgressBar } from "../../ui";
import { describe, displayName, shortGpuName, shortModelName } from "./modelsText";

export interface StatusHeaderProps {
  info: BackendInfo;
  engine: EngineStatus | null;
  engineError: string | null;
  hardware: HardwareInfo | null;
  hardwareError: string | null;
  /** Modelo carregado ou selecionado (o `active` da lista), se houver. */
  selected: LocalModel | null;
  onEngineChange: (status: EngineStatus) => void;
  onLoad: (model: LocalModel) => void;
  onUnload: () => void;
  onRetry: () => void;
  busy: boolean;
  /** Muda para abrir o diálogo de download do motor (por exemplo, do guia de boas-vindas). */
  openDownloadToken?: number;
  /** Muda para abrir o log do motor (por exemplo, do guia de boas-vindas). */
  openLogToken?: number;
  /** Variante marcada ao abrir o diálogo do motor (CPU quando o PC não tem placa com memória dedicada). */
  preferredVariant?: EngineVariant;
  /** Com o guia aberto, a pílula do motor mostra só o estado, sem Baixar o motor (seção 14.1). */
  hideEngineDownload?: boolean;
  /** Narrador por CLI em uso (seção 13): as pílulas mostram o CLI, o modelo e Configurar. */
  cli?: CliPill | null;
  onConfigureCli?: () => void;
}

export interface CliPill {
  name: string;
  version: string | null;
  ready: boolean | null;
  stateText: string;
  model: string | null;
  agentModel: string | null;
}

type DownloadStep =
  | { kind: "choose"; variant: EngineVariant; error: string | null }
  | { kind: "checking"; variant: EngineVariant }
  | { kind: "confirm"; release: EngineRelease; acknowledged: boolean; error: string | null }
  | { kind: "sending"; release: EngineRelease };

const GB = 2 ** 30;

function gbText(bytes: number): string {
  return `${(bytes / GB).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} GB`;
}

function Led({ tone }: { tone: "ok" | "busy" | "bad" | "off" }) {
  return <span className={`mdl-led mdl-led--${tone}`} aria-hidden="true" />;
}

/**
 * Estado da tela Modelos em três pílulas de uma linha (Este PC, Motor de IA e Narrador), na faixa do
 * cabeçalho (docs/ui-ux/14-modelos.md, seção 11). CPU e sistema ficam na dica da pílula do PC.
 */
export function StatusHeader({
  info,
  engine,
  engineError,
  hardware,
  hardwareError,
  selected,
  onEngineChange,
  onLoad,
  onUnload,
  onRetry,
  busy,
  openDownloadToken = 0,
  openLogToken = 0,
  preferredVariant = "vulkan",
  hideEngineDownload = false,
  cli = null,
  onConfigureCli,
}: StatusHeaderProps) {
  const ids = useId();
  const [download, setDownload] = useState<DownloadStep | null>(null);
  const [logOpen, setLogOpen] = useState(false);
  const downloadButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (openDownloadToken > 0) setDownload({ kind: "choose", variant: preferredVariant, error: null });
  }, [openDownloadToken]);

  useEffect(() => {
    if (openLogToken > 0) setLogOpen(true);
  }, [openLogToken]);

  const state = engine?.state ?? "stopped";
  const installed = engine?.installed ?? false;

  const checkRelease = async (variant: EngineVariant) => {
    setDownload({ kind: "checking", variant });
    try {
      const release = await fetchEngineRelease(info, variant);
      setDownload({ kind: "confirm", release, acknowledged: false, error: null });
    } catch (error) {
      setDownload({ kind: "choose", variant, error: describe(error) });
    }
  };

  const confirmDownload = async (release: EngineRelease) => {
    setDownload({ kind: "sending", release });
    try {
      onEngineChange(await installEngine(info, release.variant, !release.verifiable));
      setDownload(null);
    } catch (error) {
      setDownload({ kind: "confirm", release, acknowledged: false, error: describe(error) });
    }
  };

  /* ---------------------------------------------------------------- Este PC */
  // Como no protótipo: "RTX 3060 · 12 GB · 32 GB RAM" (o nome inteiro, a CPU e o sistema ficam na dica).
  const biggest = hardware?.gpus.slice().sort((a, b) => b.memory_bytes - a.memory_bytes) ?? [];
  const top = biggest[0];
  const ram = hardware && hardware.ram_bytes > 0 ? `${gbText(hardware.ram_bytes)} RAM` : "RAM desconhecida";
  const cpuOs = hardware ? `${hardware.cpu || "Processador desconhecido"}${hardware.os ? ` · ${hardware.os}` : ""}` : "";
  const pcTip = hardware
    ? [...biggest.map((g) => g.name), cpuOs].filter(Boolean).join(" · ")
    : undefined;
  const pc = hardwareError ? (
    <span className="mdl-pill__small mdl-pill__bad" title={hardwareError}>
      Não foi possível ler o hardware: {hardwareError}
    </span>
  ) : !hardware ? (
    <span className="mdl-pill__small">Lendo o hardware…</span>
  ) : (
    <span className="mdl-pill__small">
      {top ? (
        <>
          {shortGpuName(top.name)} ·{" "}
          {top.memory_bytes > 0 ? (
            <>
              {gbText(top.memory_bytes)}
              <span className="visually-hidden"> de vídeo</span>
            </>
          ) : (
            "memória de vídeo desconhecida"
          )}
        </>
      ) : (
        "sem placa de vídeo"
      )}{" "}
      · {ram}
      <span className="visually-hidden"> · {cpuOs}</span>
    </span>
  );

  /* ---------------------------------------------------------------- Motor */
  const variantText = engine?.variant === "cpu" ? "CPU" : "Vulkan";
  const variantTip = engine?.variant === "cpu" ? "CPU (só o processador)" : "Vulkan (usa a placa de vídeo)";
  let engineBody;
  if (!engine) {
    engineBody = (
      <span className="mdl-pill__state" role="status" title={engineError ?? undefined}>
        <Led tone={engineError ? "bad" : "off"} />
        {engineError ? `Não foi possível consultar o motor: ${engineError}` : "Consultando o motor…"}
      </span>
    );
  } else if (state === "downloading") {
    const percent = Math.round((engine.progress ?? 0) * 100);
    engineBody = (
      <>
        <span className="mdl-pill__state" role="status">
          <Led tone="busy" />
          Baixando o motor… {percent}%
        </span>
        <ProgressBar className="mdl-pill__bar" label="Progresso do download do motor" value={engine.progress ?? 0} />
      </>
    );
  } else if (!installed) {
    const failed = state === "error";
    engineBody = (
      <>
        <span className="mdl-pill__state" role="status">
          <Led tone={failed ? "bad" : "off"} />
          {failed ? "O download do motor falhou" : "Motor não instalado"}
        </span>
        {failed && engine.message ? (
          <span className="mdl-pill__small" title={engine.message}>
            {engine.message}
          </span>
        ) : null}
        {hideEngineDownload ? null : (
          <Button
            ref={downloadButton}
            size="sm"
            variant="primary"
            title="Baixa o motor de IA (llama.cpp), conferido pelo SHA-256 quando publicado"
            onClick={() => setDownload({ kind: "choose", variant: preferredVariant, error: null })}
          >
            {failed ? "Tentar de novo" : "Baixar o motor"}
          </Button>
        )}
      </>
    );
  } else if (state === "error") {
    engineBody = (
      <>
        <span className="mdl-pill__state" role="status">
          <Led tone="bad" />O motor teve um erro
        </span>
        {engine.message ? (
          <span className="mdl-pill__small" title={engine.message}>
            {engine.message}
          </span>
        ) : null}
        <Button size="sm" onClick={() => setLogOpen(true)}>
          Ver o log
        </Button>
        <Button size="sm" variant="primary" disabled={busy || !engine.active_model} onClick={onRetry}>
          Tentar de novo
        </Button>
      </>
    );
  } else {
    const label = state === "ready" ? "Motor pronto" : state === "starting" ? "Carregando o modelo…" : "Motor parado";
    const detail = `${variantText}${engine.version ? ` · ${engine.version}` : ""}${engine.verified === false ? " · sem verificação" : ""}`;
    engineBody = (
      <>
        <span className="mdl-pill__state" role="status">
          <Led tone={state === "ready" ? "ok" : state === "starting" ? "busy" : "off"} />
          {label}
        </span>
        <span
          className="mdl-pill__small"
          title={`${variantTip}${engine.version ? ` · versão ${engine.version}` : ""}${engine.verified === false ? " · instalado sem verificação de integridade" : ""}`}
        >
          {detail}
        </span>
        {state === "ready" || state === "starting" ? (
          <Button size="sm" disabled={busy} onClick={onUnload}>
            Parar
          </Button>
        ) : null}
      </>
    );
  }

  /* -------------------------------------------------------------- Narrador */
  const isLoaded = !!selected && state === "ready" && engine?.active_model === selected.id;
  const isLoading = !!selected && state === "starting" && engine?.active_model === selected.id;
  // Carregado: só quantização e tamanho (o botão Descarregar e o Motor pronto já dizem o estado).
  const narratorDetail = selected
    ? `${selected.quant ? `${selected.quant} · ` : ""}${formatBytes(selected.size_bytes)}${isLoaded ? "" : isLoading ? " · carregando…" : " · selecionado"}`
    : "";
  const narrator = !selected ? (
    <>
      <b className="mdl-pill__main">Nenhum modelo</b>
      <span className="mdl-pill__small">escolha ou baixe um</span>
    </>
  ) : (
    <>
      <b className="mdl-pill__main" title={displayName(selected.name)}>
        {shortModelName(selected.name, selected.quant)}
      </b>
      <span className="mdl-pill__small" title={narratorDetail}>
        {narratorDetail}
      </span>
      {isLoaded || isLoading ? (
        <Button size="sm" disabled={busy} onClick={onUnload}>
          Descarregar
        </Button>
      ) : (
        <Button
          size="sm"
          variant="primary"
          disabled={busy || !installed || state === "downloading" || !selected.complete}
          onClick={() => onLoad(selected)}
        >
          Carregar
        </Button>
      )}
    </>
  );

  const cliWarning = "Com um CLI, o texto da Jornada sai deste computador para o serviço do CLI.";
  const pills = cli ? (
    <>
      <section className="mdl-pill mdl-pill--pc" aria-label="Onde o Narrador roda" title={cliWarning}>
        <span className="mdl-pill__small">
          Narrador por CLI · fora deste PC<span className="visually-hidden">. {cliWarning}</span>
        </span>
      </section>
      <section className="mdl-pill" aria-label="CLI">
        <span className="mdl-pill__state" role="status">
          <Led tone={cli.ready === false ? "bad" : cli.ready ? "ok" : "off"} />
          {cli.name} {cli.stateText}
        </span>
        {cli.version ? <span className="mdl-pill__small">CLI {cli.version}</span> : null}
      </section>
      <section className="mdl-pill" aria-label="Narrador">
        <b className="mdl-pill__main" title={cli.model ?? undefined}>
          {cli.model ?? "modelo padrão"}
        </b>
        <span className="mdl-pill__small">agentes: {cli.agentModel ?? "o mesmo"}</span>
        {onConfigureCli ? (
          <Button size="sm" onClick={onConfigureCli}>
            Configurar
          </Button>
        ) : null}
      </section>
    </>
  ) : (
    <>
      <section className="mdl-pill mdl-pill--pc" aria-label="Este PC" title={pcTip}>
        {pc}
      </section>
      <section className="mdl-pill" aria-label="Motor de IA">
        {engineBody}
      </section>
      <section className="mdl-pill" aria-label="Narrador">
        {narrator}
      </section>
    </>
  );

  return (
    <div className="mdl-pills">
      {pills}

      <Dialog
        open={download !== null}
        title="Baixar o motor de IA"
        onClose={() => {
          if (download?.kind !== "sending") setDownload(null);
        }}
        dismissible={download?.kind !== "sending"}
        returnFocusRef={downloadButton}
        actions={
          download?.kind === "choose" || download?.kind === "checking" ? (
            <>
              <Button disabled={download.kind === "checking"} onClick={() => setDownload(null)}>
                Cancelar
              </Button>
              <Button
                variant="primary"
                loading={download.kind === "checking"}
                onClick={() => void checkRelease(download.variant)}
              >
                {download.kind === "checking" ? "Consultando o tamanho…" : "Continuar"}
              </Button>
            </>
          ) : download?.kind === "confirm" || download?.kind === "sending" ? (
            <>
              <Button disabled={download.kind === "sending"} onClick={() => setDownload(null)}>
                Cancelar
              </Button>
              <Button
                variant="primary"
                loading={download.kind === "sending"}
                disabled={download.kind === "confirm" && !download.release.verifiable && !download.acknowledged}
                onClick={() => void confirmDownload(download.release)}
              >
                Confirmar download
              </Button>
            </>
          ) : null
        }
      >
        {download?.kind === "choose" || download?.kind === "checking" ? (
          <>
            <fieldset className="variants">
              <legend>Variante do motor</legend>
              <label className="check">
                <input
                  type="radio"
                  name={`${ids}-variant`}
                  value="vulkan"
                  checked={download.variant === "vulkan"}
                  disabled={download.kind === "checking"}
                  onChange={() => setDownload({ kind: "choose", variant: "vulkan", error: null })}
                />
                Vulkan (padrão; usa a placa de vídeo AMD, NVIDIA ou Intel)
              </label>
              <label className="check">
                <input
                  type="radio"
                  name={`${ids}-variant`}
                  value="cpu"
                  checked={download.variant === "cpu"}
                  disabled={download.kind === "checking"}
                  onChange={() => setDownload({ kind: "choose", variant: "cpu", error: null })}
                />
                CPU (só o processador; mais lento)
              </label>
            </fieldset>
            {download.kind === "choose" && download.error ? (
              <p className="callout callout--danger" role="alert">
                Erro: {download.error}
              </p>
            ) : null}
          </>
        ) : download?.kind === "confirm" || download?.kind === "sending" ? (
          <>
            <p>
              Baixar {download.release.name} ({formatBytes(download.release.size)}), versão {download.release.tag}, dos
              releases oficiais do llama.cpp no GitHub?
            </p>
            {download.release.verifiable ? (
              <p>A integridade do arquivo será conferida pelo SHA-256 publicado.</p>
            ) : (
              <>
                <p className="callout callout--warn" role="alert">
                  Atenção: o GitHub não publicou o SHA-256 deste arquivo, então não é possível verificar se ele chegou
                  íntegro. Só continue se aceitar esse risco.
                </p>
                {download.kind === "confirm" ? (
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={download.acknowledged}
                      onChange={(event) => setDownload({ ...download, acknowledged: event.target.checked })}
                    />
                    Entendo o risco e quero baixar sem verificação
                  </label>
                ) : null}
              </>
            )}
            {download.kind === "confirm" && download.error ? (
              <p className="callout callout--danger" role="alert">
                Erro: {download.error}
              </p>
            ) : null}
          </>
        ) : null}
      </Dialog>

      <Dialog
        open={logOpen}
        size="wide"
        title="Log do motor de IA"
        onClose={() => setLogOpen(false)}
        actions={<Button onClick={() => setLogOpen(false)}>Fechar</Button>}
      >
        {engine?.message ? <p>{engine.message}</p> : null}
        <pre className="log" tabIndex={0} aria-label="Final do log do motor">
          {engine?.log || "O log está vazio."}
        </pre>
      </Dialog>
    </div>
  );
}
