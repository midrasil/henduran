import { useEffect, useId, useRef, useState, type RefObject } from "react";

import { formatBytes, type EngineStatus, type LocalModel } from "../../api/engine";
import { ACTIVE_DOWNLOAD_STATES, DOWNLOAD_STATE_LABEL, type DownloadItem } from "../../api/hub";
import { Badge, Button, ListCard, PixelIcon, ProgressBar, type BadgeTone } from "../../ui";
import { FitBadge } from "../FitBadge";
import { describe, displayName, plural, qualityNote } from "./modelsText";

/** Cards de filtro do cartão Downloads. */
export type LibraryFilter = "todos" | "baixando" | "baixados";

export interface LibraryCardProps {
  models: LocalModel[];
  /** Id do modelo selecionado (o `active` da lista). */
  selectedId: string | null;
  engine: EngineStatus | null;
  downloads: DownloadItem[];
  downloadsError: string | null;
  filter: LibraryFilter;
  onFilter: (filter: LibraryFilter) => void;
  /** Mostrar ocultos (opção do menu de filtros da coluna da esquerda). */
  showHidden: boolean;
  /** Id do modelo com uma ação em andamento (carregar, ocultar, descarregar). */
  pendingModel: string | null;
  onLoad: (model: LocalModel) => void;
  onUnload: () => void;
  onToggleHidden: (model: LocalModel) => void;
  onDelete: (model: LocalModel) => void;
  onCancel: (id: string) => Promise<void>;
  onRetry: (id: string) => Promise<void>;
  onForget: (id: string) => Promise<void>;
  /** Abre o diálogo Carregar do computador. */
  onOpenPc: () => void;
  /** Reabre o guia de boas-vindas (só no vazio de Todos; docs/ui-ux/14-modelos.md, seção 14). */
  onOpenGuide?: () => void;
  /** Título "Downloads" (o foco volta para ele depois de apagar um modelo). */
  headingRef?: RefObject<HTMLHeadingElement | null>;
}

/** Como no protótipo: etiqueta simples para o andamento; só o erro e o concluído ganham cor. */
const TONE: Record<DownloadItem["state"], BadgeTone> = {
  queued: "neutral",
  downloading: "neutral",
  verifying: "neutral",
  done: "success",
  error: "danger",
  cancelled: "neutral",
  interrupted: "neutral",
};

function bytesLabel(item: DownloadItem): string {
  if (item.total_bytes > 0) {
    const done = item.done_bytes > 0 ? formatBytes(item.done_bytes) : "0 MB";
    return `${done} de ${formatBytes(item.total_bytes)}`;
  }
  return item.done_bytes > 0 ? `${formatBytes(item.done_bytes)} baixados` : "";
}

/** Frase anunciada (uma vez) quando um download muda de estado; nunca a cada porcento. */
function announcement(item: DownloadItem): string | null {
  switch (item.state) {
    case "done":
      return item.verified
        ? `${item.name}: download concluído e SHA-256 conferido.`
        : `${item.name}: download concluído sem verificação de integridade.`;
    case "error":
      return `${item.name}: erro no download. ${item.error?.message ?? ""}`.trim();
    case "cancelled":
      return `${item.name}: download cancelado.`;
    case "verifying":
      return `${item.name}: conferindo o SHA-256.`;
    case "downloading":
      return `${item.name}: download iniciado.`;
    default:
      return null;
  }
}

/**
 * Cartão **Downloads** da aba Modelos (docs/ui-ux/14-modelos.md, seção 11): no topo o que está
 * baixando, interrompido ou com erro; abaixo os modelos baixados (também os de pastas extras),
 * de onde se carrega. Cards de filtro Todos, Baixando e Baixados e o botão Carregar do computador.
 */
export function LibraryCard(props: LibraryCardProps) {
  const { models, downloads, filter, showHidden, engine } = props;
  const ids = useId();
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [live, setLive] = useState("");
  const seen = useRef<Map<string, string>>(new Map());

  useEffect(() => {
    const messages: string[] = [];
    for (const item of downloads) {
      if (seen.current.get(item.id) !== item.state) {
        const text = seen.current.has(item.id) || item.state !== "done" ? announcement(item) : null;
        if (text) messages.push(text);
        seen.current.set(item.id, item.state);
      }
    }
    if (messages.length) setLive(messages.join(" "));
  }, [downloads]);

  const run = async (id: string, action: () => Promise<void>) => {
    setBusy(id);
    setActionError(null);
    try {
      await action();
    } catch (err) {
      setActionError(describe(err));
    } finally {
      setBusy(null);
    }
  };

  const modelIds = new Set(models.map((m) => m.id));
  /** Download concluído de cada modelo (para mostrar a conferência do SHA-256 no cartão dele). */
  const doneFor = new Map(downloads.filter((d) => d.state === "done" && d.model_id).map((d) => [d.model_id!, d]));
  const pending = downloads.filter((d) => d.state !== "done");
  // Concluído sem modelo correspondente na lista (por exemplo, apagado depois): fica visível para Remover da lista.
  const orphans = downloads.filter((d) => d.state === "done" && !(d.model_id && modelIds.has(d.model_id)));
  const shown = models.filter((m) => showHidden || !m.hidden);
  const activeNow = downloads.filter((d) => ACTIVE_DOWNLOAD_STATES.has(d.state)).length;
  const counts: Record<LibraryFilter, number> = {
    todos: pending.length + shown.length + orphans.length,
    baixando: pending.length,
    baixados: shown.length + orphans.length,
  };
  const filters: [LibraryFilter, string][] = [
    ["todos", "Todos"],
    ["baixando", "Baixando"],
    ["baixados", "Baixados"],
  ];
  const showPending = filter !== "baixados" ? pending : [];
  const showDone = filter !== "baixando";
  const installed = engine?.installed ?? false;
  const visibleModels = models.filter((m) => !m.hidden).length;

  const empty =
    filter === "todos"
      ? "Nada por aqui ainda. Baixe uma sugestão da lista ou use Carregar do computador para achar modelos que você já tem."
      : filter === "baixando"
        ? "Nenhum download em andamento."
        : "Nenhum modelo baixado ainda.";
  const nothing = showPending.length === 0 && (!showDone || (shown.length === 0 && orphans.length === 0));

  return (
    <section className="mdl-lib surface-parchment" aria-labelledby={`${ids}-title`}>
      <div className="mdl-lib__head">
        <div className="mdl-lib__row">
          <h3 id={`${ids}-title`} ref={props.headingRef} tabIndex={-1} className="mdl-lib__title">
            Downloads
          </h3>
          <div className="mdl-lib__acts">
            <div className="mdl-fcards" role="group" aria-label="Mostrar em Downloads">
              {filters.map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`mdl-fcard${filter === key ? " mdl-fcard--on" : ""}`}
                  aria-pressed={filter === key}
                  onClick={() => props.onFilter(key)}
                >
                  {label} <b>{counts[key]}</b>
                </button>
              ))}
            </div>
            <Button
              variant="primary"
              title="Procura arquivos .gguf neste computador e usa o modelo de onde ele está"
              onClick={props.onOpenPc}
            >
              <PixelIcon name="dice" /> Carregar do computador
            </Button>
          </div>
        </div>
        <p className="mdl-lib__meta">
          {plural(visibleModels, "modelo baixado", "modelos baixados")}
          {activeNow ? ` · ${plural(activeNow, "baixando agora", "baixando agora")}` : ""}
        </p>
      </div>

      <div className="mdl-lib__body">
        <p className="visually-hidden" aria-live="polite" data-testid="downloads-live">
          {live}
        </p>
        {props.downloadsError ? <p className="text-danger">Não foi possível consultar os downloads: {props.downloadsError}</p> : null}
        {actionError ? (
          <p className="callout callout--danger" role="alert">
            Erro: {actionError}
          </p>
        ) : null}

        {showPending.length ? (
          <ul className="card-list" aria-label="Downloads em andamento">
            {showPending.map((item) => (
              <DownloadCard key={item.id} ids={ids} item={item} busy={busy} run={run} {...props} />
            ))}
          </ul>
        ) : null}
        {showPending.some((d) => !ACTIVE_DOWNLOAD_STATES.has(d.state)) ? (
          <p className="hint">Remover da lista um download não concluído apaga o que já foi baixado; Retomar continua de onde parou.</p>
        ) : null}

        {showDone && (shown.length || orphans.length) ? (
          <>
            {!installed && shown.length ? <p className="hint">Baixe o motor de IA antes de carregar um modelo.</p> : null}
            <ul className="card-list" aria-label="Modelos baixados">
              {orphans.map((item) => (
                <DownloadCard key={item.id} ids={ids} item={item} busy={busy} run={run} {...props} />
              ))}
              {shown.map((m) => (
                <ModelCard key={m.id} ids={ids} model={m} done={doneFor.get(m.id) ?? null} {...props} />
              ))}
            </ul>
          </>
        ) : null}

        {nothing ? (
          <p className="hint mdl-lib__empty">
            {empty}
            {filter === "todos" && props.onOpenGuide ? (
              <>
                {" "}
                <Button size="sm" onClick={props.onOpenGuide}>
                  Abrir o guia de primeiros passos
                </Button>
              </>
            ) : null}
          </p>
        ) : null}
      </div>
    </section>
  );
}

function DownloadCard({
  ids,
  item,
  busy,
  run,
  onCancel,
  onRetry,
  onForget,
}: { ids: string; item: DownloadItem; busy: string | null; run: (id: string, action: () => Promise<void>) => Promise<void> } & LibraryCardProps) {
  const nameId = `${ids}-d-${item.id}`;
  const activeNow = ACTIVE_DOWNLOAD_STATES.has(item.state);
  const canRetry = item.state === "error" || item.state === "cancelled" || item.state === "interrupted";
  const percent = Math.round(item.progress * 100);
  const speed = activeNow && item.speed_bps > 0 ? `${formatBytes(item.speed_bps)}/s` : "";
  return (
    <ListCard
      title={item.name}
      titleId={nameId}
      tags={<Badge tone={TONE[item.state]}>{DOWNLOAD_STATE_LABEL[item.state]}</Badge>}
      meta={
        <>
          {item.repo}
          {item.parts > 1 ? ` · ${item.parts} partes` : ""}
          {bytesLabel(item) ? ` · ${bytesLabel(item)}` : ""}
          {item.state === "downloading" && item.total_bytes > 0 ? ` · ${percent}%` : ""}
          {speed ? ` · ${speed}` : ""}
        </>
      }
      actions={
        <>
          {activeNow ? (
            <Button size="sm" aria-describedby={nameId} disabled={busy === item.id} onClick={() => void run(item.id, () => onCancel(item.id))}>
              Cancelar
            </Button>
          ) : null}
          {canRetry ? (
            <Button
              size="sm"
              variant="primary"
              aria-describedby={nameId}
              disabled={busy === item.id}
              onClick={() => void run(item.id, () => onRetry(item.id))}
            >
              Retomar
            </Button>
          ) : null}
          {!activeNow ? (
            <Button
              size="sm"
              variant="ghost"
              aria-describedby={nameId}
              disabled={busy === item.id}
              onClick={() => void run(item.id, () => onForget(item.id))}
            >
              Remover da lista
            </Button>
          ) : null}
        </>
      }
    >
      {item.total_bytes > 0 && item.state !== "done" ? (
        <ProgressBar labelledBy={nameId} valueText={`${percent}%`} value={item.progress} />
      ) : null}
      {item.state === "done" ? <Verification item={item} /> : null}
      {item.error ? (
        <p className="text-danger mdl-note--icon">
          <PixelIcon name="warning" /> {item.error.message}
        </p>
      ) : item.state === "interrupted" ? (
        <p className="text-danger">Download interrompido (o app foi fechado). Use Retomar para continuar de onde parou.</p>
      ) : null}
    </ListCard>
  );
}

function Verification({ item }: { item: DownloadItem }) {
  return (
    <p className={item.verified ? "text-ok" : "callout callout--warn"}>
      {item.verified ? (
        <>
          <PixelIcon name="check" /> SHA-256 conferido.
        </>
      ) : (
        (item.warning ?? "Sem SHA-256 publicado: o arquivo não pôde ser conferido.")
      )}
    </p>
  );
}

function ModelCard({
  ids,
  model,
  done,
  engine,
  selectedId,
  pendingModel,
  showHidden,
  onLoad,
  onUnload,
  onToggleHidden,
  onDelete,
}: { ids: string; model: LocalModel; done: DownloadItem | null } & LibraryCardProps) {
  const nameId = `${ids}-m-${model.id}`;
  const state = engine?.state ?? "stopped";
  const installed = engine?.installed ?? false;
  const isActive = engine?.active_model === model.id;
  const loaded = isActive && state === "ready";
  const loading = isActive && state === "starting";
  const selected = selectedId === model.id;
  const note = qualityNote(model.quant);
  const busy = pendingModel !== null;
  return (
    <ListCard
      title={displayName(model.name)}
      titleId={nameId}
      selected={loaded}
      className={model.hidden && showHidden ? "mdl-dim" : ""}
      tags={
        <>
          {loaded ? (
            <Badge tone="info" icon={<PixelIcon name="star" />}>
              Carregado
            </Badge>
          ) : loading ? (
            <Badge tone="info" icon={<PixelIcon name="hourglass" />}>
              Carregando…
            </Badge>
          ) : selected ? (
            <Badge tone="accent" icon={<PixelIcon name="pin" />}>
              Selecionado
            </Badge>
          ) : null}
          {model.source === "extra" ? <Badge>Pasta extra</Badge> : null}
          {model.hidden ? <Badge>Oculto</Badge> : null}
        </>
      }
      meta={
        <>
          {model.quant ?? "quantização desconhecida"} · {formatBytes(model.size_bytes)}
          {model.parts > 1 ? ` · ${model.parts} partes` : ""} · <FitBadge fit={model.fit} />
        </>
      }
      actions={
        <>
          {loaded || loading ? (
            <Button size="sm" aria-describedby={nameId} disabled={busy} onClick={onUnload}>
              Descarregar
            </Button>
          ) : (
            <Button
              size="sm"
              variant="primary"
              aria-describedby={nameId}
              title={model.fit === "pesado_demais" ? "Pesado demais para este PC" : "Ajusta o contexto e as camadas na placa de vídeo"}
              loading={pendingModel === model.id}
              disabled={!installed || !model.complete || model.fit === "pesado_demais" || state === "downloading" || busy}
              onClick={() => onLoad(model)}
            >
              Carregar…
            </Button>
          )}
          <Button
            size="sm"
            aria-describedby={nameId}
            title={model.hidden ? "Volta a aparecer na lista" : "Esconde da lista sem apagar o arquivo"}
            disabled={busy}
            onClick={() => onToggleHidden(model)}
          >
            {model.hidden ? "Mostrar na lista" : "Ocultar"}
          </Button>
          {model.removable !== false ? (
            <Button size="sm" variant="danger" aria-describedby={nameId} disabled={busy} onClick={() => onDelete(model)}>
              Apagar do disco
            </Button>
          ) : model.source === "extra" ? (
            <span className="hint">O Henduran não apaga modelos de pastas extras.</span>
          ) : null}
        </>
      }
    >
      {note ? <p className="mdl-note">{note}</p> : null}
      {model.fit === "pesado_demais" ? <p className="mdl-note">Pesado demais para este PC: não pode ser carregado.</p> : null}
      {!model.complete ? <p className="text-danger">Faltam partes deste modelo.</p> : null}
      {model.source === "extra" && model.folder ? (
        <p className="mdl-note">
          Caminho: <code className="path">{model.folder}</code>
        </p>
      ) : null}
      {done ? <Verification item={done} /> : null}
    </ListCard>
  );
}
