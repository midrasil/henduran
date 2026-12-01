import { useId } from "react";

import { CLI_INFO, CLI_NAMES, cliStateText, type CliName, type CliStatuses } from "../../api/narrator";
import { Badge, Button, PixelIcon } from "../../ui";
import { CliModelFields, TestResult, type CliForm } from "./WelcomeGuide";

export interface CliPaneProps {
  cli: CliStatuses | null;
  cliChecking: boolean;
  cliError: string | null;
  selected: CliName;
  onSelect: (name: CliName) => void;
  /** Provedor em uso (`local`, `cli-claude`, `cli-opencode`, `cli-codex` ou `fake`). */
  active: string;
  /** Modelos gravados do CLI em uso (para saber se os campos mudaram). */
  activeModels: { model: string | null; agent_model: string | null } | null;
  forms: Record<CliName, CliForm>;
  onForm: (name: CliName, patch: Partial<CliForm>) => void;
  onRecheck: () => void;
  onTest: (name: CliName) => void;
  onUse: (name: CliName) => void;
  onBackToLocal: () => void;
  busy: boolean;
}

/**
 * Visão **Por CLI** da aba Modelos (docs/ui-ux/14-modelos.md, seção 13): à esquerda os CLIs com o estado;
 * à direita o cartão do CLI escolhido, com os modelos, Testar conexão e Usar (ou Voltar para o modelo local).
 */
export function CliPane(props: CliPaneProps) {
  const ids = useId();
  const name = props.selected;
  const about = CLI_INFO[name];
  const status = props.cli?.[name];
  const ready = !!status?.ready;
  const inUse = props.active === name;
  const form = props.forms[name];
  const changed =
    inUse &&
    !!props.activeModels &&
    ((form.model.trim() || null) !== (props.activeModels.model ?? null) || (form.agent.trim() || null) !== (props.activeModels.agent_model ?? null));

  const row = (cli: CliName) => {
    const s = props.cli?.[cli];
    const state = props.active === cli ? "Em uso" : s?.ready ? "Pronto para usar" : cliStateText(s);
    const tone = props.active === cli ? "success" : s?.ready ? "accent" : s ? "warn" : "neutral";
    return (
      <label key={cli} className={`mdl-clirow${props.selected === cli ? " mdl-clirow--on" : ""}`}>
        <input type="radio" name={`${ids}-cli`} value={cli} checked={props.selected === cli} onChange={() => props.onSelect(cli)} />
        <b>{CLI_INFO[cli].name}</b>
        <Badge tone={tone}>{state}</Badge>
      </label>
    );
  };

  const problem = !status ? null : !status.installed ? (
    <div className="mdl-gbad" role="alert">
      <PixelIcon name="warning" />
      <div>
        <b>O {about.name} não foi encontrado neste computador.</b>
        <p>
          Instale o {about.name} ({about.site}) e clique em Procurar de novo. O Henduran procura o comando <code>{about.bin}</code>.
        </p>
        <Button size="sm" loading={props.cliChecking} onClick={props.onRecheck}>
          Procurar de novo
        </Button>
      </div>
    </div>
  ) : status.logged_in === false ? (
    <div className="mdl-gbad" role="alert">
      <PixelIcon name="warning" />
      <div>
        <b>O {about.name} está sem login.</b>
        <p>
          Abra um terminal, rode <code>{about.login}</code> e faça o login. O Henduran nunca vê a sua senha nem o seu token.
        </p>
        <Button size="sm" loading={props.cliChecking} onClick={props.onRecheck}>
          Conferir de novo
        </Button>
      </div>
    </div>
  ) : !status.ready ? (
    <div className="mdl-gbad" role="alert">
      <PixelIcon name="warning" />
      <div>
        <b>O {about.name} não está pronto.</b>
        <p>{status.message}</p>
        <Button size="sm" loading={props.cliChecking} onClick={props.onRecheck}>
          Conferir de novo
        </Button>
      </div>
    </div>
  ) : null;

  return (
    <div className="mdl-split mdl-split--cli">
      <aside className="mdl-side mdl-cliside" aria-label="CLIs">
        <p className="mdl-cliside__lead">
          Use uma ferramenta de linha de comando de IA que você já assina, em vez de um modelo neste computador. Bom para máquinas sem placa de vídeo.
        </p>
        <fieldset className="mdl-clirows">
          <legend className="visually-hidden">CLI</legend>
          {CLI_NAMES.map(row)}
        </fieldset>
        {props.cliError ? <p className="text-danger">Não foi possível conferir os CLIs: {props.cliError}</p> : null}
        <p className="mdl-cliwarn">
          <PixelIcon name="warning" />
          <span>
            Com um CLI, <b>o texto da Jornada sai deste computador</b> para o serviço do CLI, pela sua conta. Os seus modelos baixados continuam em{" "}
            <b>Neste computador</b>.
          </span>
        </p>
      </aside>

      <section className="mdl-lib mdl-clicard surface-parchment" aria-labelledby={`${ids}-title`}>
        <div className="mdl-lib__head">
          <div className="mdl-lib__row">
            <h3 id={`${ids}-title`} className="mdl-lib__title">
              {about.name}
            </h3>
            <div className="mdl-lib__acts">
              {inUse ? (
                <>
                  {changed ? (
                    <Button variant="primary" disabled={props.busy || !ready} onClick={() => props.onUse(name)}>
                      Aplicar os modelos
                    </Button>
                  ) : null}
                  <Button disabled={props.busy} title="Volta a usar o modelo deste computador" onClick={props.onBackToLocal}>
                    Voltar para o modelo local
                  </Button>
                </>
              ) : (
                <Button
                  variant="primary"
                  disabled={!ready || props.busy}
                  aria-describedby={ready ? undefined : `${ids}-why`}
                  title={ready ? "O Narrador passa a usar este CLI a partir da próxima resposta" : "Resolva o aviso abaixo primeiro"}
                  onClick={() => props.onUse(name)}
                >
                  Usar o {about.name}
                </Button>
              )}
            </div>
          </div>
          <p className="mdl-lib__meta mdl-clicard__chips">
            {status?.installed && status.version ? <Badge>CLI {status.version}</Badge> : null}
            {status?.ready && status.account ? <Badge tone="success">Logado · {status.account}</Badge> : null}
            {inUse ? <Badge tone="success">Em uso</Badge> : null}
            {!status ? <span>{props.cliChecking ? "Conferindo o CLI…" : ""}</span> : null}
            {!ready ? (
              <span className="visually-hidden" id={`${ids}-why`}>
                Resolva o aviso abaixo primeiro.
              </span>
            ) : null}
          </p>
        </div>
        <div className="mdl-lib__body mdl-clicard__body">
          {problem}
          <CliModelFields ids={ids} name={name} status={status} form={form} disabled={!ready} onChange={(patch) => props.onForm(name, patch)} />
          <div className="mdl-gtest">
            <Button size="sm" disabled={!ready} loading={form.test === "busy"} onClick={() => props.onTest(name)}>
              {form.test === "busy" ? "Testando…" : "Testar conexão"}
            </Button>
            <TestResult form={form} />
          </div>
          <p className="mdl-gsmall">
            O Henduran roda o {about.name} <b>sem nenhuma ferramenta</b> (não lê nem grava arquivos, não executa nada) e numa pasta temporária vazia. A
            troca vale a partir da próxima resposta do Narrador.
          </p>
        </div>
      </section>
    </div>
  );
}
