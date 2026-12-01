import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import type { BackendInfo } from "../../api/backend";
import {
  fetchEngineRelease,
  formatBytes,
  type EngineStatus,
  type HardwareInfo,
  type LocalModel,
  type ModelFit,
  type ModelSuggestion,
} from "../../api/engine";
import { ACTIVE_DOWNLOAD_STATES, licenseLabel, type DownloadItem } from "../../api/hub";
import { CLI_INFO, CLI_NAMES, cliStateText, type CliName, type CliStatus, type CliStatuses } from "../../api/narrator";
import { Badge, Button, PixelIcon, ProgressBar, TextField } from "../../ui";
import { FitBadge } from "../FitBadge";
import { displayName, plural, qualityNote, shortGpuName } from "./modelsText";

export type GuidePath = "local" | "cli";

/** Onde o jogador está no guia (vive na tela Modelos, para reabrir onde parou). */
export interface GuideNav {
  path: GuidePath | null;
  step: number;
  cliSel: CliName;
  cliPicked: boolean;
  pick: string | null;
}

export const INITIAL_GUIDE: GuideNav = { path: null, step: 0, cliSel: "cli-claude", cliPicked: false, pick: null };

/** Campos de modelo e resultado do teste de cada CLI (compartilhados com a visão Por CLI). */
export interface CliForm {
  model: string;
  agent: string;
  test: "busy" | { ok: boolean; text: string } | null;
}

export interface WelcomeGuideProps {
  info: BackendInfo;
  hardware: HardwareInfo | null;
  engine: EngineStatus | null;
  models: LocalModel[];
  suggestions: ModelSuggestion[] | null;
  downloads: DownloadItem[];
  cli: CliStatuses | null;
  /** Um CLI está sendo conferido de novo (Procurar/Conferir de novo). */
  cliChecking: boolean;
  cliForms: Record<CliName, CliForm>;
  nav: GuideNav;
  /** Muda o guia; `focusTitle` leva o foco ao título do passo depois de desenhar. */
  onNav: (patch: Partial<GuideNav>, focusTitle?: boolean) => void;
  /** Incrementa para levar o foco ao título do passo. */
  focusToken: number;
  /** Uma ação de carregar está em andamento. */
  loading: boolean;
  onEngineDownload: () => void;
  onEngineLog: () => void;
  onOpenRepo: (repo: string) => void;
  onSearchTerm: (term: string) => void;
  onSearchOthers: () => void;
  onOpenPc: () => void;
  onCancelDownload: (id: string) => Promise<void>;
  onLoad: (model: LocalModel) => void;
  onAdjustLoad: (model: LocalModel) => void;
  onCliForm: (cli: CliName, patch: Partial<CliForm>) => void;
  onRecheckCli: () => void;
  onTestCli: (cli: CliName) => void;
  onUseCli: (cli: CliName) => void;
  copyText: (text: string) => Promise<void>;
  onToast: (text: string) => void;
  onSkip: () => void;
  onFinish: () => void;
  /** Aberto pelo diálogo Configurar modelo da Nova Jornada: o concluído oferece Voltar à Nova Jornada. */
  onBackToJourney?: (() => void) | undefined;
}

type StepState = "todo" | "busy" | "done" | "bad";
interface StepInfo {
  title: string;
  state: StepState;
  sub: string;
}

const suggestionFit = (s: ModelSuggestion): ModelFit => s.fit ?? (s.gpu ? "gpu" : "cpu_lento");

/** Regra aprovada (14.5, item 1): Neste computador quando alguma sugestão cabe na placa; senão, Por CLI. */
export function recommendedPath(suggestions: ModelSuggestion[] | null): GuidePath {
  if (!suggestions) return "local";
  return suggestions.some((s) => suggestionFit(s) === "gpu") ? "local" : "cli";
}

function biggestGpu(hardware: HardwareInfo | null) {
  return hardware?.gpus.slice().sort((a, b) => b.memory_bytes - a.memory_bytes)[0] ?? null;
}

function gb(bytes: number): string {
  return `${(bytes / 2 ** 30).toLocaleString("pt-BR", { maximumFractionDigits: 0 })} GB`;
}

function hardwareLine(hardware: HardwareInfo | null): string {
  if (!hardware) return "lendo o hardware…";
  const gpu = biggestGpu(hardware);
  const video = gpu ? `${gpu.name} · ${gpu.memory_bytes > 0 ? `${gb(gpu.memory_bytes)} de vídeo` : "memória de vídeo desconhecida"}` : "sem placa de vídeo";
  return `${video} · ${hardware.ram_bytes > 0 ? `${gb(hardware.ram_bytes)} de RAM` : "RAM desconhecida"}`;
}

const activeDownload = (downloads: DownloadItem[]) => downloads.find((d) => ACTIVE_DOWNLOAD_STATES.has(d.state)) ?? null;

/** "18 de 40 MB" a partir da mensagem do motor ("Baixando o motor de IA… 18 / 40 MB"). */
function engineBytes(message: string): string {
  const m = /(\d+)\s*\/\s*(\d+)\s*MB/.exec(message);
  return m ? `${m[1]} de ${m[2]} MB` : "";
}

/**
 * Guia de boas-vindas da tela Modelos (docs/ui-ux/14-modelos.md, seção 14): primeira entrada com os dois
 * caminhos (Neste computador ou Por CLI) e, depois de escolher, três passos com uma ação principal por vez.
 * O progresso atualiza no lugar, sem remontar os controles (o foco não pula).
 */
export function WelcomeGuide(props: WelcomeGuideProps) {
  const { engine, models, nav } = props;
  const ids = useId();
  const titleRef = useRef<HTMLHeadingElement>(null);
  const visible = models.filter((m) => !m.hidden);
  const rec = recommendedPath(props.suggestions);
  const localDone = !!engine && engine.provider === "local" && engine.state === "ready" && !!engine.active_model;
  const cliDone = !!engine && engine.provider.startsWith("cli-");
  const done = nav.path === "local" ? localDone : nav.path === "cli" ? cliDone : false;
  const wasDone = useRef(done);

  useEffect(() => {
    if (props.focusToken > 0) titleRef.current?.focus();
  }, [props.focusToken]);

  // Concluir troca o conteúdo inteiro (o botão some): o foco vai ao título "O Narrador tem voz".
  useEffect(() => {
    if (done && !wasDone.current) titleRef.current?.focus();
    wasDone.current = done;
  }, [done]);

  if (!nav.path) {
    return <ChoiceScreen {...props} rec={rec} titleRef={titleRef} ids={ids} />;
  }

  if (done) {
    return (
      <div className="mdl-guide mdl-guide--solo">
        <FinishCard {...props} titleRef={titleRef} />
      </div>
    );
  }

  const steps = nav.path === "cli" ? cliSteps(props) : localSteps(props, visible);
  const index = Math.min(nav.step, steps.length - 1);
  const where = nav.path === "cli" ? "Por CLI" : "Neste computador";
  const content = nav.path === "cli" ? cliStep(props, index, ids) : localStep(props, index, visible, ids);
  const hintId = `${ids}-hint`;

  return (
    <div className="mdl-guide">
      <GuideAside {...props} rec={rec} steps={steps} index={index} ids={ids} />
      <section className="mdl-gcard surface-parchment" aria-labelledby={`${ids}-title`}>
        <div className="mdl-gcard__head">
          <div className="mdl-gcard__titles">
            <span className="mdl-gcard__eye" id={`${ids}-eye`}>
              {where} · passo {index + 1} de {steps.length}
            </span>
            <h3 id={`${ids}-title`} ref={titleRef} tabIndex={-1} className="mdl-gcard__title" aria-describedby={`${ids}-eye`}>
              {content.title}
            </h3>
          </div>
          <Button variant="ghost" className="mdl-gcard__skip" title="Fecha o guia e mostra a tela completa. Para voltar a ele, use Abrir o guia de primeiros passos em Downloads." onClick={props.onSkip}>
            Pular: já sei o que fazer
          </Button>
        </div>
        <div className="mdl-gcard__body">{content.body}</div>
        <div className="mdl-gcard__foot">
          {index > 0 ? (
            <Button onClick={() => props.onNav({ step: index - 1 }, true)}>
              <PixelIcon name="back" /> Passo anterior
            </Button>
          ) : null}
          <span className="mdl-gcard__sp" />
          {content.hint ? (
            <span className="mdl-gcard__hint" id={hintId}>
              {content.hint}
            </span>
          ) : null}
          {content.main ? content.main(content.hint ? hintId : undefined) : null}
        </div>
      </section>
    </div>
  );
}

/* --------------------------------------------------------------- moldura */

interface Content {
  title: ReactNode;
  body: ReactNode;
  hint?: string | undefined;
  /** Ação principal do rodapé; recebe o id do motivo, quando há. */
  main?: (hintId: string | undefined) => ReactNode;
}

function GuideAside(props: WelcomeGuideProps & { rec: GuidePath; steps: StepInfo[]; index: number; ids: string }) {
  const { nav, rec, steps, index, ids } = props;
  const choose = (path: GuidePath) => {
    if (path === nav.path) return;
    props.onNav({ path, step: firstOpen(path === "cli" ? cliSteps({ ...props, nav: { ...nav, path } }) : localSteps(props, props.models.filter((m) => !m.hidden))) });
  };
  const option = (path: GuidePath, label: string) => (
    <label className={`mdl-grad${nav.path === path ? " mdl-grad--on" : ""}`}>
      <input type="radio" name={`${ids}-path`} value={path} checked={nav.path === path} onChange={() => choose(path)} />
      <span className="mdl-grad__dot" aria-hidden="true" />
      <span className="mdl-grad__text">
        <b>{label}</b>
        {rec === path ? <small>Recomendado para este PC</small> : null}
      </span>
    </label>
  );
  return (
    <aside className="mdl-gside" aria-label="Guia: onde o Narrador roda e passos">
      <fieldset className="mdl-gside__group">
        <legend className="mdl-gside__lab">Onde o Narrador roda</legend>
        <div className="mdl-gside__radios">
          {option("local", "Neste computador")}
          {option("cli", "Por CLI")}
        </div>
      </fieldset>
      <p className="mdl-gside__lab" id={`${ids}-steps`}>
        Passos
      </p>
      <ol className="mdl-gsteps" aria-labelledby={`${ids}-steps`}>
        {steps.map((s, n) => (
          <li key={n}>
            <button
              type="button"
              className={`mdl-gstep mdl-gstep--${s.state}`}
              aria-current={index === n ? "step" : undefined}
              aria-label={`Passo ${n + 1}: ${s.title}, ${s.sub}`}
              onClick={() => props.onNav({ step: n }, true)}
            >
              <span className="mdl-gstep__num" aria-hidden="true">
                {s.state === "done" ? <PixelIcon name="check" /> : s.state === "bad" ? <PixelIcon name="warning" /> : n + 1}
              </span>
              <span className="mdl-gstep__lbl">
                <b>{s.title}</b>
                <small>{s.sub}</small>
              </span>
            </button>
          </li>
        ))}
      </ol>
      <div className="mdl-gside__mini">
        <p>
          <b>Este PC:</b> {hardwareLine(props.hardware)}
        </p>
        {nav.path === "cli" ? (
          <p className="mdl-cliwarn">
            <PixelIcon name="warning" /> <span>Por CLI, <b>o texto da Jornada sai deste computador</b>.</span>
          </p>
        ) : (
          <p>Neste computador, nada da Jornada sai daqui.</p>
        )}
      </div>
    </aside>
  );
}

const firstOpen = (steps: StepInfo[]) => {
  const i = steps.findIndex((s) => s.state !== "done");
  return i < 0 ? steps.length - 1 : i;
};

function Ok({ children }: { children: ReactNode }) {
  return (
    <div className="mdl-gok" role="status">
      <PixelIcon name="check" />
      <div>{children}</div>
    </div>
  );
}

function Bad({ title, children }: { title: ReactNode; children?: ReactNode }) {
  return (
    <div className="mdl-gbad" role="alert">
      <PixelIcon name="warning" />
      <div>
        <b>{title}</b>
        {children}
      </div>
    </div>
  );
}

function Spinner() {
  return <span className="mdl-spin" aria-hidden="true" />;
}

/* ------------------------------------------------- primeira entrada */

function ChoiceScreen(props: WelcomeGuideProps & { rec: GuidePath; titleRef: React.RefObject<HTMLHeadingElement | null>; ids: string }) {
  const { rec, hardware, cli, ids } = props;
  const gpu = biggestGpu(hardware);
  const runnable = (props.suggestions ?? []).filter((s) => suggestionFit(s) !== "pesado_demais" && s.size_bytes);
  const sizes = runnable.map((s) => s.size_bytes as number);
  const range = sizes.length
    ? sizes.length === 1 || Math.min(...sizes) === Math.max(...sizes)
      ? `cerca de ${formatBytes(sizes[0] as number)}`
      : `de ${formatBytes(Math.min(...sizes))} a ${formatBytes(Math.max(...sizes))}`
    : "o tamanho aparece antes de baixar";
  const detected = CLI_NAMES.map((name) => `${CLI_INFO[name].name}: ${cliStateText(cli?.[name]).toLowerCase()}`).join(" · ");
  const fact = (kind: "ok" | "warn" | "need", text: ReactNode) => (
    <li className={`mdl-gfact mdl-gfact--${kind}`}>
      <PixelIcon name={kind === "ok" ? "check" : kind === "warn" ? "warning" : "hourglass"} />
      <span>
        <span className="visually-hidden">{kind === "ok" ? "Vantagem: " : kind === "warn" ? "Atenção: " : "Precisa: "}</span>
        {text}
      </span>
    </li>
  );
  const card = (path: GuidePath, title: string, lead: string, facts: ReactNode, steps: string, button: string) => (
    <section className={`mdl-gopt${rec === path ? " mdl-gopt--rec" : ""}`} aria-labelledby={`${ids}-o-${path}`}>
      <div className="mdl-gopt__head">
        <h4 id={`${ids}-o-${path}`}>{title}</h4>
        {rec === path ? <Badge tone="accent">Recomendado para este PC</Badge> : null}
      </div>
      <p className="mdl-gopt__lead">{lead}</p>
      <ul className="mdl-gfacts">{facts}</ul>
      <p className="mdl-gopt__pre">
        <b>3 passos:</b> {steps}
      </p>
      <Button variant={rec === path ? "primary" : "secondary"} onClick={() => props.onNav({ path, step: 0 }, true)}>
        {button} <PixelIcon name="next" />
      </Button>
    </section>
  );
  const local = card(
    "local",
    "Neste computador",
    "Um modelo de IA roda no seu PC, pelo motor llama.cpp.",
    <>
      {fact("ok", "Nada sai deste computador: a Jornada fica só aqui.")}
      {fact("ok", "Sem custo por resposta; depois de baixar, funciona sem internet.")}
      {rec === "local" && gpu && gpu.memory_bytes > 0
        ? fact("ok", `Rápido com a sua placa de vídeo (${gb(gpu.memory_bytes)}).`)
        : fact("warn", "Nenhum modelo sugerido cabe na placa de vídeo deste PC: o modelo roda na CPU, devagar.")}
      {fact("need", `Baixar o motor de IA (uma vez) e um modelo (${range}).`)}
    </>,
    "motor de IA · um modelo · carregar",
    "Começar neste computador",
  );
  const viaCli = card(
    "cli",
    "Por CLI",
    "Usa o Claude Code, o OpenCode ou o Codex, com a assinatura que você já tem.",
    <>
      {fact("ok", "Não precisa de placa de vídeo: a IA roda no serviço do CLI.")}
      {fact("warn", "O texto da Jornada sai deste computador e cada resposta gasta a cota da sua assinatura.")}
      {fact("need", `Um dos CLIs instalado e com login. Neste PC: ${detected}.`)}
    </>,
    "ferramenta · instalação e login · modelo e teste",
    "Começar por CLI",
  );
  const why =
    rec === "local" ? (
      <>
        A sua placa{gpu ? ` (${shortGpuName(gpu.name)}, ${gb(gpu.memory_bytes)})` : ""} roda bem os modelos sugeridos, então recomendamos <b>Neste computador</b>.
      </>
    ) : (
      <>
        Os modelos sugeridos não cabem na placa de vídeo deste PC e rodariam na CPU, devagar; por isso recomendamos <b>Por CLI</b>. Os dois caminhos funcionam.
      </>
    );
  return (
    <div className="mdl-guide mdl-guide--solo">
      <section className="mdl-gcard surface-parchment" aria-labelledby={`${ids}-title`}>
        <div className="mdl-gcard__head">
          <div className="mdl-gcard__titles">
            <span className="mdl-gcard__eye">Primeiros passos</span>
            <h3 id={`${ids}-title`} ref={props.titleRef} tabIndex={-1} className="mdl-gcard__title">
              Vamos dar uma voz ao Narrador
            </h3>
          </div>
          <Button variant="ghost" className="mdl-gcard__skip" title="Fecha o guia e mostra a tela completa. Para voltar a ele, use Abrir o guia de primeiros passos em Downloads." onClick={props.onSkip}>
            Pular: já sei o que fazer
          </Button>
        </div>
        <div className="mdl-gcard__body">
          <p className="mdl-gp">O Narrador é a IA que conta a sua Jornada. Escolha onde ele vai rodar; dá para trocar depois, nesta mesma tela.</p>
          <div className="mdl-ghw">
            <PixelIcon name="spark" />
            <div>
              <b>Este PC:</b> {hardwareLine(hardware)}
              <br />
              <span>{why}</span>
            </div>
          </div>
          <div className="mdl-gopts">{rec === "local" ? [local, viaCli] : [viaCli, local]}</div>
        </div>
      </section>
    </div>
  );
}

/* ------------------------------------------------- Neste computador */

function localSteps(props: WelcomeGuideProps, visible: LocalModel[]): StepInfo[] {
  const e = props.engine;
  const installed = e?.installed ?? false;
  const dl = activeDownload(props.downloads);
  const loading = e?.provider === "local" && e.state === "starting";
  const pct = Math.round((e?.progress ?? 0) * 100);
  return [
    {
      title: "Motor de IA",
      state: installed ? "done" : e?.state === "downloading" ? "busy" : e?.state === "error" ? "bad" : "todo",
      sub: installed ? "Instalado" : e?.state === "downloading" ? `Baixando… ${pct}%` : e?.state === "error" ? "Falhou; tente de novo" : "A fazer",
    },
    {
      title: "Um modelo",
      state: visible.length ? "done" : dl ? "busy" : "todo",
      sub: visible.length ? displayName(visible[0]!.name) : dl ? `Baixando… ${Math.round(dl.progress * 100)}%` : "A fazer",
    },
    {
      title: "Carregar",
      state: loading ? "busy" : "todo",
      sub: loading ? "Carregando…" : "A fazer",
    },
  ];
}

function localStep(props: WelcomeGuideProps, index: number, visible: LocalModel[], ids: string): Content {
  if (index === 0) return engineStep(props);
  if (index === 1) return modelStep(props, visible, ids);
  return loadStep(props, visible, ids);
}

function EngineSize({ info, variant }: { info: BackendInfo; variant: "vulkan" | "cpu" }) {
  const [size, setSize] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    fetchEngineRelease(info, variant)
      .then((r) => active && setSize(formatBytes(r.size)))
      .catch(() => active && setSize(""));
    return () => {
      active = false;
    };
  }, [info, variant]);
  return <>{size === null ? "consultando…" : size || "aparece antes de baixar"}</>;
}

function engineStep(props: WelcomeGuideProps): Content {
  const e = props.engine;
  const gpu = biggestGpu(props.hardware);
  const hasGpu = !!gpu && gpu.memory_bytes > 0;
  const installed = e?.installed ?? false;
  const downloading = e?.state === "downloading";
  const failed = !installed && e?.state === "error";
  const variant = hasGpu ? "vulkan" : "cpu";
  const next = (hintId?: string) => (
    <Button variant="primary" aria-describedby={hintId} onClick={() => props.onNav({ step: 1 }, true)}>
      Próximo: escolher um modelo <PixelIcon name="next" />
    </Button>
  );
  const body = (
    <>
      <p className="mdl-gp">O motor é o programa que faz o modelo de IA funcionar neste computador (llama.cpp, de código aberto). Você baixa uma vez.</p>
      <dl className="mdl-gdl">
        <dt>Versão</dt>
        <dd>{hasGpu ? "Vulkan, para a sua placa de vídeo" : "CPU (este PC não tem placa de vídeo com memória dedicada)"}</dd>
        <dt>Tamanho</dt>
        <dd>{installed ? "já baixado" : <EngineSize info={props.info} variant={variant} />}</dd>
      </dl>
      {installed ? (
        <Ok>
          <b>Motor instalado.</b> {e?.variant === "cpu" ? "CPU" : "Vulkan"}
          {e?.version ? ` · versão ${e.version}` : ""}.
        </Ok>
      ) : downloading ? (
        <Progress label="Baixando o motor…" value={e?.progress ?? 0} meta={engineBytes(e?.message ?? "")} />
      ) : failed ? (
        <Bad title="O download do motor não terminou.">
          <p>{e?.message || "A conexão caiu no meio do download."} Nada foi instalado.</p>
          <Button size="sm" onClick={props.onEngineLog}>
            Ver o log
          </Button>
        </Bad>
      ) : null}
    </>
  );
  if (installed) return { title: "Baixar o motor de IA", body, main: next };
  if (downloading) return { title: "Baixar o motor de IA", body, hint: "O download continua enquanto você escolhe o modelo.", main: next };
  return {
    title: "Baixar o motor de IA",
    body,
    main: () => (
      <Button variant="primary" onClick={props.onEngineDownload}>
        {failed ? "Tentar de novo" : "Baixar o motor"}
      </Button>
    ),
  };
}

function Progress({ label, value, meta, extra }: { label: string; value: number; meta: string; extra?: ReactNode }) {
  const pct = Math.round(Math.min(1, Math.max(0, value)) * 100);
  return (
    <div className="mdl-gprog">
      <div className="mdl-gprog__row">
        <b>{label}</b>
        <span aria-hidden="true">{pct}%</span>
      </div>
      <ProgressBar value={value} label={label} tone="purple" />
      <div className="mdl-gprog__row">
        <small>{meta}</small>
        {extra}
      </div>
    </div>
  );
}

function modelStep(props: WelcomeGuideProps, visible: LocalModel[], ids: string): Content {
  const dl = activeDownload(props.downloads);
  const gpu = biggestGpu(props.hardware);
  const all = (props.suggestions ?? []).map((s, idx) => ({ s, idx, fit: suggestionFit(s) }));
  const fits = all.filter((x) => x.fit !== "pesado_demais").sort((a, b) => (a.fit === b.fit ? 0 : a.fit === "gpu" ? -1 : 1));
  const out = all.filter((x) => x.fit === "pesado_demais");
  const primary = visible.length || dl ? -1 : 0;
  const list = (
    <>
      {props.suggestions === null ? <p className="mdl-gp">Lendo as sugestões para este PC…</p> : null}
      <ul className="mdl-gsugs" aria-label="Sugestões para este PC">
        {fits.map(({ s, fit }, n) => {
          const titleId = `${ids}-s-${n}`;
          return (
            <li key={`${s.search}-${s.quant}`} className={`mdl-gsug${n === 0 ? " mdl-gsug--top" : ""}`}>
              <div className="mdl-gsug__name">
                <b id={titleId}>{s.name}</b>
                {n === 0 ? <Badge tone="accent">Sugestão principal</Badge> : null}
              </div>
              <div className="mdl-gsug__meta">
                {s.quant}
                {s.size_bytes ? ` · ${formatBytes(s.size_bytes)}` : ""} · <FitBadge fit={fit} />
                {s.license ? ` · ${licenseLabel(s.license)}` : ""}
              </div>
              <small className="mdl-gsug__why">{s.why}</small>
              <div className="mdl-gsug__acts">
                {s.repo ? (
                  <Button
                    size="sm"
                    variant={n === primary ? "primary" : "secondary"}
                    aria-describedby={titleId}
                    disabled={!!dl}
                    title="Abre os arquivos deste repositório para escolher e confirmar o download"
                    onClick={() => props.onOpenRepo(s.repo as string)}
                  >
                    Baixar…
                  </Button>
                ) : (
                  <Button size="sm" variant={n === primary ? "primary" : "secondary"} aria-describedby={titleId} onClick={() => props.onSearchTerm(s.search)}>
                    Buscar este modelo
                  </Button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      {out.length ? (
        <p className="mdl-gsmall">
          {plural(out.length, "sugestão ficou", "sugestões ficaram")} de fora por ser pesada demais para este PC: {out.map((x) => x.s.name).join(", ")}.
        </p>
      ) : null}
      <div className="mdl-galt">
        <span className="mdl-gsmall">Prefere outro jeito?</span>
        <Button size="sm" onClick={props.onSearchOthers}>
          <PixelIcon name="search" /> Buscar outros modelos
        </Button>
        <Button size="sm" onClick={props.onOpenPc}>
          Já tenho modelos neste PC
        </Button>
      </div>
    </>
  );
  if (visible.length) {
    const m = visible[0]!;
    return {
      title: "Escolher um modelo",
      body: (
        <>
          <Ok>
            <b>Você já tem um modelo:</b> {displayName(m.name)} ({m.quant ? `${m.quant}, ` : ""}
            {formatBytes(m.size_bytes)}){m.source === "extra" && m.folder ? `, usado de onde está, em ${m.folder}` : ", baixado"}.
          </Ok>
          <details className="mdl-gmore">
            <summary>Baixar outro modelo</summary>
            {list}
          </details>
        </>
      ),
      main: () => (
        <Button variant="primary" onClick={() => props.onNav({ step: 2 }, true)}>
          Próximo: carregar o modelo <PixelIcon name="next" />
        </Button>
      ),
    };
  }
  const intro =
    gpu && gpu.memory_bytes > 0 && recommendedPath(props.suggestions) === "local"
      ? `Sugestões para a sua placa (${gb(gpu.memory_bytes)} de vídeo) e memória (${props.hardware ? gb(props.hardware.ram_bytes) : "?"}). Se não souber qual escolher, fique com a sugestão principal. Nada é baixado sem a sua confirmação.`
      : "Os modelos sugeridos não cabem na placa de vídeo deste PC: rodam na CPU, devagar. Se a espera incomodar, o caminho Por CLI está à esquerda.";
  return {
    title: "Escolher um modelo",
    body: dl ? (
      <>
        <Progress
          label={`Baixando ${dl.name}…`}
          value={dl.progress}
          meta={`${dl.total_bytes > 0 ? `${formatBytes(dl.done_bytes)} de ${formatBytes(dl.total_bytes)}` : ""}${dl.speed_bps > 0 ? ` · ${formatBytes(dl.speed_bps)}/s` : ""}${dl.state === "verifying" ? " · conferindo o SHA-256" : ""}`}
          extra={
            <Button size="sm" onClick={() => void props.onCancelDownload(dl.id).then(() => props.onToast("Download cancelado."))}>
              Cancelar
            </Button>
          }
        />
        <p className="mdl-gsmall">Pode sair desta tela: o download continua e aparece em Downloads.</p>
        <details className="mdl-gmore">
          <summary>Ver as outras sugestões</summary>
          {list}
        </details>
      </>
    ) : (
      <>
        <p className="mdl-gp">{intro}</p>
        {list}
      </>
    ),
    hint: dl ? "Espere o download terminar." : "Escolha um modelo primeiro.",
    main: (hintId) => (
      <Button disabled aria-describedby={hintId}>
        Próximo: carregar o modelo <PixelIcon name="next" />
      </Button>
    ),
  };
}

function loadStep(props: WelcomeGuideProps, visible: LocalModel[], ids: string): Content {
  const e = props.engine;
  if (!e?.installed) {
    return {
      title: "Carregar o modelo",
      body: (
        <Bad title="Falta o motor de IA.">
          <p>Sem o motor, o modelo não roda.</p>
          <Button size="sm" onClick={() => props.onNav({ step: 0 }, true)}>
            Ir para o passo 1
          </Button>
        </Bad>
      ),
    };
  }
  if (!visible.length) {
    return {
      title: "Carregar o modelo",
      body: (
        <Bad title="Falta um modelo.">
          <p>Baixe uma sugestão ou use um modelo que você já tem.</p>
          <Button size="sm" onClick={() => props.onNav({ step: 1 }, true)}>
            Ir para o passo 2
          </Button>
        </Bad>
      ),
    };
  }
  const pick = visible.find((m) => m.id === props.nav.pick) ?? visible.find((m) => m.id === e.active_model) ?? visible[0]!;
  const busy = props.loading || (e.provider === "local" && e.state === "starting");
  const gpu = biggestGpu(props.hardware);
  const failed = e.state === "error";
  const quality = qualityNote(pick.quant);
  return {
    title: "Carregar o modelo",
    body: (
      <>
        <p className="mdl-gp">Carregar põe o modelo na memória para o Narrador responder. Leva alguns instantes e fica assim até você descarregar ou fechar o Henduran.</p>
        {visible.length > 1 ? (
          <fieldset className="mdl-gpick">
            <legend className="visually-hidden">Modelo para carregar</legend>
            {visible.map((m) => (
              <label key={m.id} className={`mdl-gpick__opt${m.id === pick.id ? " mdl-gpick__opt--on" : ""}`}>
                <input type="radio" name={`${ids}-pick`} value={m.id} checked={m.id === pick.id} onChange={() => props.onNav({ pick: m.id })} />
                <span className="mdl-grad__dot" aria-hidden="true" />
                <b>{displayName(m.name)}</b>
                <span className="mdl-gsug__meta">
                  {m.quant ? `${m.quant} · ` : ""}
                  {formatBytes(m.size_bytes)} · <FitBadge fit={m.fit} />
                </span>
              </label>
            ))}
          </fieldset>
        ) : null}
        <div className="mdl-gsug">
          <div className="mdl-gsug__name">
            <b>{displayName(pick.name)}</b>
            {pick.quant ? <Badge>{pick.quant}</Badge> : null}
          </div>
          <div className="mdl-gsug__meta">
            {formatBytes(pick.size_bytes)} · <FitBadge fit={pick.fit} />
          </div>
          {quality ? <small className="mdl-gsug__why">{quality}</small> : null}
          <dl className="mdl-gdl">
            <dt>Contexto</dt>
            <dd>{(pick.options?.context_size ?? 4096).toLocaleString("pt-BR")} tokens</dd>
            <dt>Placa de vídeo</dt>
            <dd>
              {gpu && gpu.memory_bytes > 0
                ? pick.options && pick.options.gpu_layers !== "auto"
                  ? `${pick.options.gpu_layers} camadas`
                  : "camadas no automático"
                : "não usa (só CPU)"}
            </dd>
          </dl>
          <div className="mdl-gsug__acts">
            <Button size="sm" disabled={busy} onClick={() => props.onAdjustLoad(pick)}>
              Ajustar e carregar…
            </Button>
            <span className="mdl-gsmall">Os padrões servem para a maioria.</span>
          </div>
        </div>
        {busy ? (
          <p className="mdl-gp" role="status">
            <Spinner /> Carregando o modelo na memória…
          </p>
        ) : failed ? (
          <Bad title="O modelo não carregou.">
            <p>{e.message || "O motor teve um erro."}</p>
            <Button size="sm" onClick={props.onEngineLog}>
              Ver o log
            </Button>
          </Bad>
        ) : null}
      </>
    ),
    main: () => (
      <Button variant="primary" loading={busy} onClick={() => props.onLoad(pick)}>
        {busy ? "Carregando…" : failed ? "Tentar de novo" : "Carregar o modelo"}
      </Button>
    ),
  };
}

/* -------------------------------------------------------------- Por CLI */

function cliSteps(props: WelcomeGuideProps): StepInfo[] {
  const { nav, cli, cliChecking } = props;
  const status = cli?.[nav.cliSel];
  const form = props.cliForms[nav.cliSel];
  const tested = !!form.test && form.test !== "busy";
  const inUse = props.engine?.provider === nav.cliSel;
  return [
    { title: "Ferramenta", state: nav.cliPicked ? "done" : "todo", sub: nav.cliPicked ? CLI_INFO[nav.cliSel].name : "A fazer" },
    {
      title: "Instalação e login",
      state: !nav.cliPicked ? "todo" : cliChecking || !status ? "busy" : status.ready ? "done" : "bad",
      sub: !nav.cliPicked ? "A fazer" : cliChecking || !status ? "Conferindo…" : status.ready ? "Pronto" : cliStateText(status),
    },
    {
      title: "Modelo e teste",
      state: inUse ? "done" : form.test === "busy" ? "busy" : "todo",
      sub: inUse ? "Em uso" : form.test === "busy" ? "Testando…" : tested ? "Testado; falta Usar" : "A fazer",
    },
  ];
}

function cliStep(props: WelcomeGuideProps, index: number, ids: string): Content {
  if (index === 0) return toolStep(props, ids);
  if (index === 1) return installStep(props);
  return cliModelStep(props, ids);
}

function toolStep(props: WelcomeGuideProps, ids: string): Content {
  const { nav, cli } = props;
  const option = (name: CliName) => {
    const status = cli?.[name];
    const state = cliStateText(status);
    const on = nav.cliSel === name;
    return (
      <label key={name} className={`mdl-gcli${on ? " mdl-gcli--on" : ""}`}>
        <input type="radio" name={`${ids}-cli`} value={name} checked={on} onChange={() => props.onNav({ cliSel: name, cliPicked: false })} />
        <span className="mdl-gcli__head">
          <span className="mdl-grad__dot" aria-hidden="true" />
          <b>{CLI_INFO[name].name}</b>
          <Badge tone={state === "Com login" || state === "Pronto" ? "success" : state === "Conferindo…" ? "neutral" : "warn"}>{state}</Badge>
        </span>
        <small>{CLI_INFO[name].about}</small>
        {status?.version ? <small className="mdl-gsmall">CLI {status.version}</small> : null}
      </label>
    );
  };
  return {
    title: "Escolher a ferramenta",
    body: (
      <>
        <p className="mdl-gp">Escolha a ferramenta de IA de linha de comando que você já assina. O Henduran conversa com ela neste computador, e a IA roda no serviço dela.</p>
        <fieldset className="mdl-gclis">
          <legend className="visually-hidden">CLI do Narrador</legend>
          {CLI_NAMES.map(option)}
        </fieldset>
        <p className="mdl-gsmall">
          O Henduran roda o CLI <b>sem nenhuma ferramenta</b>: ele não lê nem grava arquivos e não executa nada, numa pasta temporária vazia.
        </p>
      </>
    ),
    main: () => (
      <Button variant="primary" onClick={() => props.onNav({ cliPicked: true, step: 1 }, true)}>
        Continuar com o {CLI_INFO[nav.cliSel].name} <PixelIcon name="next" />
      </Button>
    ),
  };
}

function installStep(props: WelcomeGuideProps): Content {
  const name = props.nav.cliSel;
  const about = CLI_INFO[name];
  const status: CliStatus | undefined = props.cli?.[name];
  const copy = (text: string, what: string) =>
    void props.copyText(text).then(
      () => props.onToast(`${what} copiado: ${text}`),
      () => props.onToast(`Não foi possível copiar. ${what}: ${text}`),
    );
  if (props.cliChecking || !status) {
    return {
      title: "Instalar e entrar",
      body: (
        <p className="mdl-gp" role="status">
          <Spinner /> Procurando o {about.name} neste computador…
        </p>
      ),
      main: () => (
        <Button variant="primary" loading>
          Conferindo…
        </Button>
      ),
    };
  }
  if (status.ready) {
    return {
      title: `${about.name} pronto`,
      body: (
        <Ok>
          <b>
            {about.name} {status.version} encontrado
            {status.logged_in ? ", com login" : ""}
          </b>
          {status.account ? ` (${status.account})` : ""}.
        </Ok>
      ),
      main: () => (
        <Button variant="primary" onClick={() => props.onNav({ step: 2 }, true)}>
          Próximo: modelo e teste <PixelIcon name="next" />
        </Button>
      ),
    };
  }
  if (!status.installed) {
    return {
      title: "Instalar e entrar",
      body: (
        <>
          <Bad title={`O ${about.name} não foi encontrado neste computador.`}>
            <ol className="mdl-gol">
              <li>Instale o {about.name} seguindo as instruções do site oficial ({about.site}).</li>
              <li>
                Volte aqui e clique em <b>Procurar de novo</b>.
              </li>
            </ol>
            <p className="mdl-gsmall">
              O Henduran procura o comando <code>{about.bin}</code>.
            </p>
            <Button size="sm" onClick={() => copy(about.site, "Endereço")}>
              <PixelIcon name="copy" /> Copiar o endereço do site
            </Button>
          </Bad>
          <p className="mdl-gsmall">
            Não quer instalar nada? O caminho <b>Neste computador</b> está à esquerda.
          </p>
        </>
      ),
      main: () => (
        <Button variant="primary" onClick={props.onRecheckCli}>
          Procurar de novo
        </Button>
      ),
    };
  }
  if (status.logged_in === false) {
    return {
      title: "Instalar e entrar",
      body: (
        <Bad title={`O ${about.name} está instalado, mas sem login.`}>
          <ol className="mdl-gol">
            <li>Abra um terminal (no menu Iniciar, procure “Terminal”).</li>
            <li>
              Rode <code>{about.login}</code> e faça o login como ele pedir.
            </li>
            <li>
              Volte aqui e clique em <b>Conferir de novo</b>.
            </li>
          </ol>
          <p className="mdl-gsmall">O login fica com o {about.name}: o Henduran nunca vê a sua senha nem o seu token.</p>
          <Button size="sm" onClick={() => copy(about.login, "Comando")}>
            <PixelIcon name="copy" /> Copiar o comando
          </Button>
        </Bad>
      ),
      main: () => (
        <Button variant="primary" onClick={props.onRecheckCli}>
          Conferir de novo
        </Button>
      ),
    };
  }
  return {
    title: "Instalar e entrar",
    body: (
      <Bad title={`O ${about.name} não está pronto.`}>
        <p>{status.message ?? "Erro desconhecido."}</p>
      </Bad>
    ),
    main: () => (
      <Button variant="primary" onClick={props.onRecheckCli}>
        Conferir de novo
      </Button>
    ),
  };
}

function cliModelStep(props: WelcomeGuideProps, ids: string): Content {
  const name = props.nav.cliSel;
  const about = CLI_INFO[name];
  const status = props.cli?.[name];
  if (!status?.ready) {
    return {
      title: "Modelo e teste",
      body: (
        <Bad title="Falta resolver o passo 2.">
          <p>O {about.name} precisa estar instalado e com login.</p>
          <Button size="sm" onClick={() => props.onNav({ step: 1 }, true)}>
            Ir para o passo 2
          </Button>
        </Bad>
      ),
    };
  }
  const form = props.cliForms[name];
  const tested = !!form.test && form.test !== "busy";
  return {
    title: "Escolher o modelo e testar",
    body: (
      <>
        <p className="mdl-cliwarn mdl-cliwarn--parch">
          <PixelIcon name="warning" />
          <span>
            <b>O texto da Jornada sai deste computador</b> para o serviço do {about.name}, pela sua conta. Cada resposta gasta a cota da sua assinatura.
          </span>
        </p>
        <CliModelFields ids={ids} name={name} status={status} form={form} onChange={(patch) => props.onCliForm(name, patch)} collapsedAgent />
        <div className="mdl-gtest">
          <Button variant={tested ? "secondary" : "primary"} loading={form.test === "busy"} onClick={() => props.onTestCli(name)}>
            {form.test === "busy" ? "Testando…" : tested ? "Testar de novo" : "Testar conexão"}
          </Button>
          <TestResult form={form} fallback="Uma pergunta curta, para ver se responde." />
        </div>
      </>
    ),
    hint: tested ? undefined : "Teste antes, se quiser.",
    main: (hintId) => (
      <Button variant={tested ? "primary" : "secondary"} aria-describedby={hintId} onClick={() => props.onUseCli(name)}>
        Usar o {about.name}
      </Button>
    ),
  };
}

/** Resultado do teste de conexão (ou a dica, antes de testar). */
export function TestResult({ form, fallback }: { form: CliForm; fallback?: string }) {
  if (form.test && form.test !== "busy") {
    return (
      <span className={`mdl-gres${form.test.ok ? "" : " mdl-gres--bad"}`} role={form.test.ok ? "status" : "alert"}>
        <PixelIcon name={form.test.ok ? "check" : "warning"} /> {form.test.text}
      </span>
    );
  }
  return fallback ? <span className="mdl-gsmall">{fallback}</span> : null;
}

/** Campos Modelo do Narrador e Modelo dos agentes (o guia recolhe o segundo em "Mais opções"). */
export function CliModelFields({
  ids,
  name,
  status,
  form,
  onChange,
  collapsedAgent = false,
  disabled = false,
}: {
  ids: string;
  name: CliName;
  status: CliStatus | undefined;
  form: CliForm;
  onChange: (patch: Partial<CliForm>) => void;
  collapsedAgent?: boolean;
  disabled?: boolean;
}) {
  const listId = `${ids}-${name}-models`;
  const agent = (
    <TextField
      id={`${ids}-${name}-agent`}
      className="mdl-gfield"
      label="Modelo dos agentes do motor (opcional)"
      hint="Quadro da Cena e Criador de NPCs. Um modelo mais rápido deixa o jogo mais ágil."
      list={listId}
      value={form.agent}
      placeholder="O mesmo do Narrador"
      disabled={disabled}
      autoComplete="off"
      spellCheck={false}
      onChange={(e) => onChange({ agent: e.target.value })}
    />
  );
  return (
    <>
      <TextField
        id={`${ids}-${name}-model`}
        className="mdl-gfield"
        label="Modelo do Narrador"
        hint={CLI_INFO[name].modelHint}
        list={listId}
        value={form.model}
        placeholder={`Padrão do ${CLI_INFO[name].name}`}
        disabled={disabled}
        autoComplete="off"
        spellCheck={false}
        onChange={(e) => onChange({ model: e.target.value, test: null })}
      />
      <datalist id={listId}>
        {(status?.models ?? []).map((m) => (
          <option key={m} value={m} />
        ))}
      </datalist>
      {collapsedAgent ? (
        <details className="mdl-gmore">
          <summary>Mais opções</summary>
          {agent}
        </details>
      ) : (
        agent
      )}
    </>
  );
}

/* ------------------------------------------------------------- concluído */

function FinishCard(props: WelcomeGuideProps & { titleRef: React.RefObject<HTMLHeadingElement | null> }) {
  const e = props.engine;
  const cli = props.nav.path === "cli";
  const loaded = props.models.find((m) => m.id === e?.active_model);
  const cliName = e && e.provider.startsWith("cli-") ? CLI_INFO[e.provider as CliName]?.name ?? e.provider : "";
  const tips = cli
    ? [
        <>
          Em <b>Por CLI</b>, troque o modelo, teste a conexão ou volte ao modelo local.
        </>,
        <>A troca vale a partir da próxima resposta do Narrador.</>,
        <>
          Na aba <b>Skills</b>, escolha estilos de narração.
        </>,
      ]
    : [
        <>
          Em <b>Downloads</b>, à direita, ficam os seus modelos, com Carregar e Descarregar.
        </>,
        <>À esquerda, sugestões e a busca de outros modelos.</>,
        <>
          Acima da lista, <b>Onde o Narrador roda</b> troca entre este computador e um CLI.
        </>,
        <>
          Na aba <b>Skills</b>, escolha estilos de narração.
        </>,
      ];
  return (
    <section className="mdl-gcard surface-parchment" aria-labelledby="mdl-gdone-title">
      <div className="mdl-gcard__head">
        <div className="mdl-gcard__titles">
          <span className="mdl-gcard__eye">Pronto</span>
          <h3 id="mdl-gdone-title" ref={props.titleRef} tabIndex={-1} className="mdl-gcard__title">
            O Narrador tem voz
          </h3>
        </div>
      </div>
      <div className="mdl-gcard__body">
        {cli ? (
          <Ok>
            <b>O Narrador agora usa o {cliName}</b>
            {e?.provider_model ? ` (${e.provider_model})` : ""}. O texto da Jornada sai deste computador, pela sua conta.
          </Ok>
        ) : (
          <Ok>
            <b>{loaded ? displayName(loaded.name) : (e?.active_model_name ?? "O modelo")}</b>
            {loaded?.quant ? ` (${loaded.quant})` : ""} está carregado e roda neste computador. Nada da sua Jornada sai daqui.
          </Ok>
        )}
        <p className="mdl-gp">Na tela Modelos você encontra:</p>
        <ul className="mdl-gtips">
          {tips.map((t, i) => (
            <li key={i}>{t}</li>
          ))}
        </ul>
      </div>
      <div className="mdl-gcard__foot">
        <span className="mdl-gcard__sp" />
        {props.onBackToJourney ? (
          <>
            <Button onClick={props.onFinish}>Ir para a tela Modelos</Button>
            <Button variant="primary" onClick={props.onBackToJourney}>
              Voltar à Nova Jornada <PixelIcon name="next" />
            </Button>
          </>
        ) : (
          <Button variant="primary" onClick={props.onFinish}>
            Ir para a tela Modelos <PixelIcon name="next" />
          </Button>
        )}
      </div>
    </section>
  );
}

