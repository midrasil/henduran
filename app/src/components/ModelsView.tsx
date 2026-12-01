import { useCallback, useEffect, useId, useRef, useState } from "react";

import type { BackendInfo } from "../api/backend";
import { cancelDownload, forgetDownload, retryDownload } from "../api/hub";
import {
  fetchHardware,
  fetchModels,
  fetchSuggestions,
  removeModel,
  selectModel,
  setModelHidden,
  startEngine,
  stopEngine,
  type EngineStatus,
  type HardwareInfo,
  type LocalModel,
  type ModelOptions,
  type ModelSuggestion,
  type ModelsResponse,
} from "../api/engine";
import type { FolderPicker } from "../api/folderPicker";
import {
  CLI_INFO,
  CLI_NAMES,
  cliStateText,
  fetchCliStatus,
  fetchNarrator,
  isCli,
  setNarratorPreferences,
  switchNarrator,
  testCli,
  testText,
  type CliName,
  type CliStatuses,
  type NarratorState,
} from "../api/narrator";
import { fetchSkills, type SkillsResponse } from "../api/skills";
import { useDownloads } from "../hooks/useDownloads";
import { Button, Dialog, PixelIcon, TabPanel, Tabs, tabId } from "../ui";
import { CliPane } from "./models/CliPane";
import { LoadModelDialog } from "./models/LoadModelDialog";
import { ModelsPane, type GuideBindings } from "./models/ModelsPane";
import { describe, displayName } from "./models/modelsText";
import { SkillsPane } from "./models/SkillsPane";
import { StatusHeader, type CliPill } from "./models/StatusHeader";
import { INITIAL_GUIDE, type CliForm, type GuideNav } from "./models/WelcomeGuide";

import "./models/Models.css";
import "./models/Guide.css";

export interface ModelsViewProps {
  info: BackendInfo;
  engine: EngineStatus | null;
  engineError: string | null;
  onEngineChange: (status: EngineStatus) => void;
  refreshEngine: () => Promise<EngineStatus | null>;
  /** Copia texto para a área de transferência (injetável nos testes). */
  copyText?: (text: string) => Promise<void>;
  /** Intervalo de consulta dos downloads ativos, em ms (os testes usam um valor curto). */
  downloadsPollMs?: number;
  /** Seletor de pasta do Windows (injetável nos testes; fora do Tauri a tela pede o caminho colado). */
  pickFolder?: FolderPicker;
  /** Aberta pelo diálogo Configurar modelo da Nova Jornada: o guia concluído oferece Voltar à Nova Jornada. */
  onBackToJourney?: () => void;
}

type ModelsTab = "modelos" | "skills";
type View = "local" | "cli";
type GuideState = "unknown" | "open" | "closed";

const defaultCopy = (text: string) => navigator.clipboard.writeText(text);
const emptyForm = (): CliForm => ({ model: "", agent: "", test: null });
const TOAST_MS = 6000;

/**
 * Tela Modelos (docs/ui-ux/14-modelos.md, seções 11, 13 e 14): faixa de cabeçalho com o título e o estado,
 * duas abas (Modelos e Skills) e, na aba Modelos, o seletor **Onde o Narrador roda** (Neste computador ou
 * Por CLI). Quem chega sem modelo vê o guia de boas-vindas. O mesmo conteúdo serve ao menu inicial, à tela
 * da Jornada e ao diálogo Configurar modelo da Nova Jornada (lá, estreito, a lista e o cartão empilham).
 */
export function ModelsView({
  info,
  engine,
  engineError,
  onEngineChange,
  refreshEngine,
  copyText = defaultCopy,
  downloadsPollMs,
  pickFolder,
  onBackToJourney,
}: ModelsViewProps) {
  const ids = useId();
  const tabsId = `${ids}-tabs`;
  const [tab, setTab] = useState<ModelsTab>("modelos");
  const [hardware, setHardware] = useState<HardwareInfo | null>(null);
  const [hardwareError, setHardwareError] = useState<string | null>(null);
  const [models, setModels] = useState<ModelsResponse | null>(null);
  const [modelsError, setModelsError] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<ModelSuggestion[] | null>(null);
  const [pendingModel, setPendingModel] = useState<string | null>(null);
  const [loadTarget, setLoadTarget] = useState<LocalModel | null>(null);
  const [removing, setRemoving] = useState<{ model: LocalModel; sending: boolean } | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [toast, setToast] = useState("");
  const [completed, setCompleted] = useState(0);
  const [engineDownloadToken, setEngineDownloadToken] = useState(0);
  const [engineLogToken, setEngineLogToken] = useState(0);
  const [skills, setSkills] = useState<SkillsResponse | null>(null);
  const [skillsError, setSkillsError] = useState<string | null>(null);
  // Onde o Narrador roda (seção 13) e guia de boas-vindas (seção 14).
  const [narrator, setNarrator] = useState<NarratorState | null>(null);
  const [narratorLoaded, setNarratorLoaded] = useState(false);
  const [cli, setCli] = useState<CliStatuses | null>(null);
  const [cliChecking, setCliChecking] = useState(false);
  const [cliError, setCliError] = useState<string | null>(null);
  const [view, setView] = useState<View>("local");
  const [cliSel, setCliSel] = useState<CliName>("cli-claude");
  const [forms, setForms] = useState<Record<CliName, CliForm>>(
    () => Object.fromEntries(CLI_NAMES.map((name) => [name, emptyForm()])) as Record<CliName, CliForm>,
  );
  const [guide, setGuide] = useState<GuideState>("unknown");
  const [guideNav, setGuideNav] = useState<GuideNav>(INITIAL_GUIDE);
  const [guideFocus, setGuideFocus] = useState(0);
  const [guideLoading, setGuideLoading] = useState(false);
  const [confirm, setConfirm] = useState<{ cli: CliName; ack: boolean; sending: boolean; error: string | null } | null>(null);
  const [switching, setSwitching] = useState(false);
  const libraryHeading = useRef<HTMLHeadingElement>(null);
  const cancelRemoveRef = useRef<HTMLButtonElement>(null);
  const cancelSwitchRef = useRef<HTMLButtonElement>(null);
  const focusTabRef = useRef(false);

  const loadModels = useCallback(async () => {
    try {
      setModels(await fetchModels(info));
      setModelsError(null);
    } catch (error) {
      setModelsError(describe(error));
    }
  }, [info]);

  const loadSkills = useCallback(async () => {
    try {
      setSkills(await fetchSkills(info));
      setSkillsError(null);
    } catch (error) {
      setSkillsError(describe(error));
    }
  }, [info]);

  const loadCli = useCallback(
    async (refresh = false) => {
      try {
        const out = await fetchCliStatus(info, refresh);
        setCli(out);
        setCliError(null);
        return out;
      } catch (error) {
        setCliError(describe(error));
        return null;
      }
    },
    [info],
  );

  const downloads = useDownloads(info, {
    ...(downloadsPollMs !== undefined ? { pollMs: downloadsPollMs } : {}),
    onCompleted: () => {
      setCompleted((n) => n + 1);
      void loadModels();
    },
  });

  useEffect(() => {
    let active = true;
    fetchHardware(info)
      .then((hw) => active && setHardware(hw))
      .catch((error: unknown) => active && setHardwareError(describe(error)));
    fetchSuggestions(info)
      .then((out) => active && setSuggestions(out.suggestions))
      .catch(() => active && setSuggestions([]));
    fetchNarrator(info)
      .then((state) => {
        if (!active) return;
        setNarrator(state);
        setForms(
          Object.fromEntries(
            CLI_NAMES.map((name) => [name, { model: state.models[name]?.model ?? "", agent: state.models[name]?.agent_model ?? "", test: null }]),
          ) as Record<CliName, CliForm>,
        );
        if (isCli(state.active)) {
          setView("cli");
          setCliSel(state.active);
        }
      })
      .catch(() => undefined)
      .finally(() => active && setNarratorLoaded(true));
    void loadCli();
    void loadModels();
    void loadSkills();
    return () => {
      active = false;
    };
  }, [info, loadModels, loadSkills, loadCli]);

  // O guia abre sozinho só na primeira vez: sem modelo, sem download, sem CLI em uso e sem ter sido pulado.
  useEffect(() => {
    if (guide !== "unknown" || !models || !downloads.loaded || !narratorLoaded) return;
    const fresh = (narrator?.welcome_guide ?? null) === null;
    const usingCli = isCli(narrator?.active) || isCli(engine?.provider);
    setGuide(fresh && models.models.length === 0 && downloads.downloads.length === 0 && !usingCli ? "open" : "closed");
  }, [guide, models, downloads.loaded, downloads.downloads.length, narratorLoaded, narrator, engine?.provider]);

  // Ao concluir ou pular o guia, o foco vai à aba Modelos.
  useEffect(() => {
    if (guide === "closed" && focusTabRef.current) {
      focusTabRef.current = false;
      document.getElementById(tabId(tabsId, "modelos"))?.focus();
    }
  }, [guide, tabsId]);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), TOAST_MS);
    return () => clearTimeout(timer);
  }, [toast]);

  const selected = models?.models.find((m) => m.id === (engine?.active_model ?? models.active)) ?? null;
  const activeProvider = engine?.provider ?? narrator?.active ?? "local";
  const guideOpen = guide === "open" && tab === "modelos";
  const hasGpu = !!hardware?.gpus.some((g) => g.memory_bytes > 0);

  /* ------------------------------------------------------------ ações */
  const run = async (id: string | null, action: () => Promise<void>) => {
    setActionError(null);
    setPendingModel(id ?? "__engine__");
    try {
      await action();
    } catch (error) {
      setActionError(describe(error));
      await refreshEngine();
    } finally {
      setPendingModel(null);
    }
  };

  const syncNarrator = async () => {
    try {
      setNarrator(await fetchNarrator(info));
    } catch {
      /* sem a rota (serviço antigo): segue com o estado do motor */
    }
  };

  const confirmLoad = async (model: LocalModel, options: ModelOptions) => {
    // Erros aparecem no próprio diálogo (que continua aberto).
    await selectModel(info, model.id, options);
    onEngineChange(await startEngine(info));
    setLoadTarget(null);
    setNotice(`Carregando ${displayName(model.name)}…`);
    // Carregar um modelo local volta o Narrador para este computador (o serviço já trocou).
    if (isCli(activeProvider)) setToast("O Narrador volta a rodar neste computador.");
    setView("local");
    void syncNarrator();
    void loadModels();
  };

  /** Carregar direto do guia, com os ajustes salvos do modelo. */
  const guideLoad = async (model: LocalModel) => {
    setGuideLoading(true);
    setActionError(null);
    try {
      await selectModel(info, model.id);
      onEngineChange(await startEngine(info));
      setNotice(`Carregando ${displayName(model.name)}…`);
      void syncNarrator();
      void loadModels();
    } catch (error) {
      setActionError(describe(error));
      await refreshEngine();
    } finally {
      setGuideLoading(false);
    }
  };

  const unload = () =>
    void run(null, async () => {
      onEngineChange(await stopEngine(info));
      setNotice("Modelo descarregado. O Narrador não responde até carregar um modelo.");
    });

  const retry = () =>
    void run(null, async () => {
      onEngineChange(await startEngine(info));
    });

  const toggleHidden = (model: LocalModel) =>
    void run(model.id, async () => {
      const hide = !model.hidden;
      await setModelHidden(info, model.id, hide);
      // Como no protótipo: ocultar o modelo carregado também o descarrega.
      if (hide && engine?.active_model === model.id && (engine.state === "ready" || engine.state === "starting")) {
        onEngineChange(await stopEngine(info));
      }
      setNotice(hide ? `${displayName(model.name)} foi para Ocultos.` : `${displayName(model.name)} voltou para a lista.`);
      await loadModels();
    });

  const confirmRemove = async (model: LocalModel) => {
    setActionError(null);
    setRemoving({ model, sending: true });
    try {
      await removeModel(info, model.id);
      setNotice(`${displayName(model.name)} foi apagado do disco.`);
      await refreshEngine();
    } catch (error) {
      setActionError(describe(error));
    } finally {
      await loadModels();
      setRemoving(null);
    }
  };

  /* ---------------------------------------------- onde o Narrador roda */
  const updateForm = (name: CliName, patch: Partial<CliForm>) => setForms((all) => ({ ...all, [name]: { ...all[name], ...patch } }));

  const recheckCli = async () => {
    setCliChecking(true);
    const out = await loadCli(true);
    setCliChecking(false);
    const name = guideOpen ? guideNav.cliSel : cliSel;
    const status = out?.[name];
    if (status) {
      setToast(status.ready ? `${CLI_INFO[name].name} encontrado${status.logged_in ? ", com login" : ""}.` : `${CLI_INFO[name].name}: ${cliStateText(status).toLowerCase()}.`);
    }
    if (guideOpen) setGuideFocus((n) => n + 1);
  };

  const runTest = async (name: CliName) => {
    updateForm(name, { test: "busy" });
    try {
      const result = await testCli(info, name, forms[name].model.trim() || null);
      updateForm(name, { test: { ok: result.ok, text: testText(result) } });
    } catch (error) {
      updateForm(name, { test: { ok: false, text: `Não respondeu: ${describe(error)}` } });
    }
  };

  const doSwitch = async (name: CliName, ack: boolean) => {
    setSwitching(true);
    setActionError(null);
    try {
      if (ack && !narrator?.cli_privacy_ack) await setNarratorPreferences(info, { cli_privacy_ack: true });
      const state = await switchNarrator(info, name, {
        model: forms[name].model.trim() || null,
        agent_model: forms[name].agent.trim() || null,
      });
      setNarrator(state);
      setConfirm(null);
      setCliSel(name);
      if (!guideOpen) setView("cli");
      setToast(`O Narrador agora usa o ${CLI_INFO[name].name}.`);
      await refreshEngine();
    } catch (error) {
      if (confirm) setConfirm({ cli: name, ack, sending: false, error: describe(error) });
      else setActionError(describe(error));
    } finally {
      setSwitching(false);
    }
  };

  const useCli = (name: CliName) => {
    // Na primeira vez, a confirmação (aviso de privacidade e cota); trocar só os modelos do CLI em uso não pergunta.
    if (narrator?.cli_privacy_ack || activeProvider === name) void doSwitch(name, false);
    else setConfirm({ cli: name, ack: false, sending: false, error: null });
  };

  const backToLocal = async () => {
    setSwitching(true);
    setActionError(null);
    try {
      setNarrator(await switchNarrator(info, "local"));
      setView("local");
      setToast("O Narrador volta ao modelo deste computador. Carregue um modelo para jogar.");
      await refreshEngine();
    } catch (error) {
      setActionError(describe(error));
    } finally {
      setSwitching(false);
    }
  };

  /* ------------------------------------------------------------ guia */
  const closeGuide = (state: "pulado" | "concluido", message?: string) => {
    focusTabRef.current = true;
    setGuide("closed");
    setView(isCli(activeProvider) ? "cli" : "local");
    if (isCli(activeProvider)) setCliSel(activeProvider);
    if (message) setToast(message);
    void setNarratorPreferences(info, { welcome_guide: state }).then(setNarrator, () => undefined);
  };

  const reopenGuide = () => {
    setTab("modelos");
    setGuide("open");
    setGuideFocus((n) => n + 1);
    void setNarratorPreferences(info, { welcome_guide: "pendente" }).then(setNarrator, () => undefined);
  };

  const guideBindings: GuideBindings | null = guideOpen
    ? {
        hardware,
        engine,
        models: models?.models ?? [],
        suggestions,
        downloads: downloads.downloads,
        cli,
        cliChecking,
        cliForms: forms,
        nav: guideNav,
        onNav: (patch, focusTitle) => {
          setGuideNav((nav) => ({ ...nav, ...patch }));
          if (focusTitle) setGuideFocus((n) => n + 1);
        },
        focusToken: guideFocus,
        loading: guideLoading,
        onEngineDownload: () => setEngineDownloadToken((n) => n + 1),
        onEngineLog: () => setEngineLogToken((n) => n + 1),
        onCancelDownload: async (id) => {
          downloads.upsert(await cancelDownload(info, id));
        },
        onLoad: (model) => void guideLoad(model),
        onAdjustLoad: setLoadTarget,
        onCliForm: updateForm,
        onRecheckCli: () => void recheckCli(),
        onTestCli: (name) => void runTest(name),
        onUseCli: useCli,
        onToast: setToast,
        onSkip: () => closeGuide("pulado", "Guia fechado. Para abrir de novo, use “Abrir o guia de primeiros passos” em Downloads."),
        onFinish: () => closeGuide("concluido"),
        onBackToJourney: onBackToJourney
          ? () => {
              closeGuide("concluido");
              onBackToJourney();
            }
          : undefined,
        onExitToSearch: () => {
          setGuide("closed");
          setView("local");
          setToast("Digite o nome de um modelo e use o globo para buscar online.");
          void setNarratorPreferences(info, { welcome_guide: "pulado" }).then(setNarrator, () => undefined);
        },
      }
    : null;

  const cliPill: CliPill | null = isCli(activeProvider)
    ? (() => {
        const status = cli?.[activeProvider];
        return {
          name: CLI_INFO[activeProvider].name,
          version: status?.version ?? engine?.provider_version ?? null,
          ready: status ? status.ready : null,
          stateText: status ? (status.ready ? "pronto" : cliStateText(status).toLowerCase()) : "em uso",
          model: engine?.provider_model ?? narrator?.models[activeProvider]?.model ?? null,
          agentModel: engine?.provider_agent_model ?? narrator?.models[activeProvider]?.agent_model ?? null,
        };
      })()
    : null;

  const cliPane =
    view === "cli" && !guideOpen ? (
      <CliPane
        cli={cli}
        cliChecking={cliChecking}
        cliError={cliError}
        selected={cliSel}
        onSelect={setCliSel}
        active={activeProvider}
        activeModels={isCli(activeProvider) ? { model: engine?.provider_model ?? null, agent_model: engine?.provider_agent_model ?? null } : null}
        forms={forms}
        onForm={updateForm}
        onRecheck={() => void recheckCli()}
        onTest={(name) => void runTest(name)}
        onUse={useCli}
        onBackToLocal={() => void backToLocal()}
        busy={switching}
      />
    ) : null;

  const activeSkills = skills?.counts.active ?? 0;
  const confirmCli = confirm ? CLI_INFO[confirm.cli] : null;
  const localLoaded = engine?.provider === "local" && (engine.state === "ready" || engine.state === "starting") ? selected : null;

  return (
    <section className="models mdl" aria-labelledby={`${ids}-title`}>
      <header className="mdl-head">
        <span className="mdl-seal" aria-hidden="true">
          <PixelIcon name="spark" size={24} />
        </span>
        <h2 id={`${ids}-title`} className="mdl-head__title">
          Modelos
        </h2>
        <StatusHeader
          info={info}
          engine={engine}
          engineError={engineError}
          hardware={hardware}
          hardwareError={hardwareError}
          selected={selected}
          onEngineChange={onEngineChange}
          onLoad={setLoadTarget}
          onUnload={unload}
          onRetry={retry}
          busy={pendingModel !== null}
          openDownloadToken={engineDownloadToken}
          openLogToken={engineLogToken}
          preferredVariant={hardware && !hasGpu ? "cpu" : "vulkan"}
          hideEngineDownload={guideOpen}
          cli={cliPill}
          onConfigureCli={() => {
            setTab("modelos");
            setView("cli");
            if (isCli(activeProvider)) setCliSel(activeProvider);
          }}
        />
      </header>

      {actionError ? (
        <p className="callout callout--danger" role="alert">
          Erro: {actionError}
        </p>
      ) : null}
      <p className="visually-hidden" aria-live="polite">
        {notice}
      </p>

      <div className="mdl-tabsrow">
        <Tabs<ModelsTab>
          items={[
            { id: "modelos", label: "Modelos" },
            {
              id: "skills",
              label: (
                <>
                  Skills
                  {activeSkills ? (
                    <>
                      {" "}
                      <span className="mdl-tab-badge" aria-hidden="true">
                        {activeSkills}
                      </span>
                      <span className="visually-hidden">
                        ({activeSkills} {activeSkills === 1 ? "ativa" : "ativas"})
                      </span>
                    </>
                  ) : null}
                </>
              ),
            },
          ]}
          value={tab}
          onChange={setTab}
          label="Partes da tela Modelos"
          idPrefix={tabsId}
          className="mdl-tabs"
        />
        {tab === "modelos" && !guideOpen && guide !== "unknown" ? (
          <RunSwitch ids={ids} view={view} active={activeProvider} onView={(next) => {
            setView(next);
            if (next === "cli" && isCli(activeProvider)) setCliSel(activeProvider);
          }} />
        ) : null}
      </div>
      <TabPanel idPrefix={tabsId} id="modelos" selected={tab === "modelos"} className="mdl-pane">
        <ModelsPane
          info={info}
          models={models}
          modelsError={modelsError}
          engine={engine}
          suggestions={suggestions}
          pendingModel={pendingModel}
          onLoad={setLoadTarget}
          onUnload={unload}
          onToggleHidden={toggleHidden}
          onDelete={(model) => setRemoving({ model, sending: false })}
          refreshToken={completed}
          downloads={downloads.downloads}
          downloadsError={downloads.error}
          onDownloadStarted={downloads.upsert}
          onCancelDownload={async (id) => {
            downloads.upsert(await cancelDownload(info, id));
          }}
          onRetryDownload={async (id) => {
            downloads.upsert(await retryDownload(info, id));
          }}
          onForgetDownload={async (id) => {
            await forgetDownload(info, id);
            downloads.drop(id);
          }}
          onFoldersChanged={() => void loadModels()}
          copyText={copyText}
          {...(pickFolder ? { pickFolder } : {})}
          libraryHeadingRef={libraryHeading}
          guide={guideBindings}
          cliPane={cliPane}
          onOpenGuide={reopenGuide}
        />
      </TabPanel>
      <TabPanel idPrefix={tabsId} id="skills" selected={tab === "skills"} className="mdl-pane">
        <SkillsPane
          info={info}
          skills={skills}
          error={skillsError}
          onReload={loadSkills}
          copyText={copyText}
          {...(pickFolder ? { pickFolder } : {})}
        />
      </TabPanel>

      <div className="mdl-toast-slot" aria-live="polite" role="status">
        {toast ? (
          <div className="mdl-toast">
            <PixelIcon name="spark" />
            <span>{toast}</span>
            <button type="button" className="mdl-toast__x" aria-label="Fechar o aviso" onClick={() => setToast("")}>
              <PixelIcon name="close-x" />
            </button>
          </div>
        ) : null}
      </div>

      <LoadModelDialog info={info} model={loadTarget} onClose={() => setLoadTarget(null)} onConfirm={confirmLoad} />

      <Dialog
        open={confirm !== null}
        title={confirmCli ? `Usar o ${confirmCli.name} como Narrador?` : ""}
        onClose={() => {
          if (!confirm?.sending && !switching) setConfirm(null);
        }}
        dismissible={!switching}
        initialFocusRef={cancelSwitchRef}
        actions={
          <>
            <Button ref={cancelSwitchRef} disabled={switching} onClick={() => setConfirm(null)}>
              Cancelar
            </Button>
            <Button variant="primary" loading={switching} onClick={() => confirm && void doSwitch(confirm.cli, confirm.ack)}>
              Usar o {confirmCli?.name}
            </Button>
          </>
        }
      >
        {confirm && confirmCli ? (
          <>
            <p>
              A partir da próxima resposta, o Narrador, o Aduran e os agentes do motor passam a usar o {confirmCli.name}
              {forms[confirm.cli].model.trim() ? ` (${forms[confirm.cli].model.trim()})` : ""}, pela sua conta.
            </p>
            <p className="callout callout--warn">
              <b>O texto da Jornada sai deste computador</b> e vai para o serviço do {confirmCli.name}. Cada resposta gasta a cota da sua assinatura.
            </p>
            {localLoaded ? (
              <p>
                O modelo local <b>{displayName(localLoaded.name)}</b> será descarregado para liberar memória. Ele continua baixado.
              </p>
            ) : null}
            <label className="check">
              <input type="checkbox" checked={confirm.ack} onChange={(e) => setConfirm({ ...confirm, ack: e.target.checked })} /> Entendi; não perguntar de
              novo
            </label>
            {confirm.error ? (
              <p className="callout callout--danger" role="alert">
                Erro: {confirm.error}
              </p>
            ) : null}
          </>
        ) : null}
      </Dialog>

      <Dialog
        open={removing !== null}
        tone="danger"
        title={`Apagar ${removing ? displayName(removing.model.name) : ""} do disco?`}
        description={
          <p>
            Isto apaga o arquivo
            {removing && removing.model.parts > 1 ? ` (todas as ${removing.model.parts} partes)` : ""} do disco e não
            pode ser desfeito. Para usar de novo, será preciso baixar outra vez.
          </p>
        }
        onClose={() => {
          if (!removing?.sending) setRemoving(null);
        }}
        dismissible={!removing?.sending}
        initialFocusRef={cancelRemoveRef}
        returnFocusRef={libraryHeading}
        actions={
          <>
            <Button ref={cancelRemoveRef} disabled={removing?.sending} onClick={() => setRemoving(null)}>
              Cancelar
            </Button>
            <Button
              variant="danger"
              loading={removing?.sending ?? false}
              onClick={() => removing && void confirmRemove(removing.model)}
            >
              Apagar do disco
            </Button>
          </>
        }
      />
    </section>
  );
}

/** Seletor "Onde o Narrador roda" na linha das abas (seção 13): só muda o que a aba mostra. */
function RunSwitch({ ids, view, active, onView }: { ids: string; view: View; active: string; onView: (view: View) => void }) {
  const option = (key: View, label: string, tip: string) => {
    const inUse = key === "local" ? active === "local" || active === "fake" : isCli(active);
    return (
      <label className={`mdl-runsw__opt${view === key ? " mdl-runsw__opt--on" : ""}`} title={tip}>
        <input type="radio" name={`${ids}-run`} value={key} checked={view === key} onChange={() => onView(key)} />
        {label}
        {inUse ? (
          <i className="mdl-runsw__inuse">
            <span aria-hidden="true">● </span>em uso
          </i>
        ) : null}
      </label>
    );
  };
  return (
    <div className="mdl-runsw" role="radiogroup" aria-labelledby={`${ids}-run-lab`}>
      <span className="mdl-runsw__lab" id={`${ids}-run-lab`}>
        Onde o Narrador roda
      </span>
      {option("local", "Neste computador", "Modelo .gguf rodando no seu PC; nada sai da máquina")}
      {option("cli", "Por CLI", "Claude Code, OpenCode ou Codex, com a sua assinatura; o texto sai da máquina")}
    </div>
  );
}

