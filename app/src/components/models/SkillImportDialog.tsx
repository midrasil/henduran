import { useEffect, useId, useRef, useState, type FormEvent, type RefObject } from "react";

import type { BackendInfo } from "../../api/backend";
import { formatBytes } from "../../api/engine";
import {
  importFolderSkill,
  importGithubSkill,
  previewFolderSkills,
  previewGithubSkills,
  type SkillCandidate,
  type SkillDetail,
  type SkillPreview,
} from "../../api/skills";
import { Badge, Button, Dialog, ListCard, TextField } from "../../ui";
import { describe, plural, SKILLS_SH_URL, skillLicense } from "./modelsText";

export type SkillImportMode = "github" | "pasta";

export interface SkillImportRequest {
  mode: SkillImportMode;
  /** Pasta já escolhida no seletor do Windows (a prévia começa sozinha). */
  path?: string;
}

export interface SkillImportDialogProps {
  info: BackendInfo;
  request: SkillImportRequest | null;
  onClose: () => void;
  onImported: (skill: SkillDetail) => void;
  copyText: (text: string) => Promise<void>;
  returnFocusRef?: RefObject<HTMLElement | null>;
}

type Step =
  | { kind: "input" }
  | { kind: "list"; preview: SkillPreview }
  | { kind: "review"; preview: SkillPreview; item: SkillCandidate };

/**
 * Importar skill (docs/ui-ux/14-modelos.md, seção 4): o jogador cola o comando do skills.sh, o
 * link ou `dono/repositório` (ou escolhe uma pasta); o serviço **lê o texto, nunca executa o
 * `npx`**, encontra as skills e mostra o conteúdo, a licença e os arquivos ignorados. Importar
 * exige "Li o conteúdo e confio nesta fonte"; a skill entra desativada.
 */
export function SkillImportDialog({ info, request, onClose, onImported, copyText, returnFocusRef }: SkillImportDialogProps) {
  const ids = useId();
  const [text, setText] = useState("");
  const [step, setStep] = useState<Step>({ kind: "input" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [trusted, setTrusted] = useState(false);
  const [notice, setNotice] = useState("");
  const headingRef = useRef<HTMLHeadingElement>(null);
  const mode = request?.mode ?? "github";

  const runPreview = async (value: string) => {
    const v = value.trim();
    if (!v) {
      setError(mode === "github" ? "Cole o comando, o link ou dono/repositório." : "Digite o caminho completo de uma pasta.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const preview = mode === "github" ? await previewGithubSkills(info, v) : await previewFolderSkills(info, v);
      const [only] = preview.skills;
      if (preview.skills.length === 1 && only) {
        setTrusted(false);
        setStep({ kind: "review", preview, item: only });
      } else {
        setStep({ kind: "list", preview });
      }
    } catch (err) {
      setError(describe(err));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    setStep({ kind: "input" });
    setError(null);
    setTrusted(false);
    setNotice("");
    setText(request?.path ?? "");
    if (request?.mode === "pasta" && request.path) void runPreview(request.path);
    // Só quando um novo pedido de importação chega.
  }, [request]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (step.kind !== "input") headingRef.current?.focus();
  }, [step.kind]);

  const doImport = async (preview: SkillPreview, item: SkillCandidate) => {
    setBusy(true);
    setError(null);
    try {
      const source = preview.source;
      const done =
        source.kind === "github"
          ? await importGithubSkill(info, {
              owner: source.owner,
              repo: source.repo,
              commit: source.commit,
              path: item.path,
              skill_md_sha256: item.skill_md_sha256,
              trusted,
            })
          : await importFolderSkill(info, { path: source.path, folder: item.path, skill_md_sha256: item.skill_md_sha256, trusted });
      onImported(done);
    } catch (err) {
      setError(describe(err));
    } finally {
      setBusy(false);
    }
  };

  const close = () => {
    if (!busy) onClose();
  };

  const title =
    step.kind === "review"
      ? "Conferir antes de importar"
      : step.kind === "list"
        ? step.preview.source.kind === "github"
          ? `Skills encontradas em ${step.preview.source.owner}/${step.preview.source.repo}`
          : "Skills encontradas na pasta"
        : mode === "github"
          ? "Importar do skills.sh ou do GitHub"
          : "Importar de uma pasta";

  const errorBox = error ? (
    <p className="callout callout--danger" role="alert">
      {error}
    </p>
  ) : null;

  let body;
  let actions;
  if (step.kind === "input") {
    body = (
      <form id={`${ids}-form`} className="mdl-confirm" onSubmit={(e: FormEvent) => (e.preventDefault(), void runPreview(text))}>
        {mode === "github" ? (
          <>
            <p>
              O skills.sh é um diretório de skills guardadas em repositórios do GitHub. Procure por lá e cole aqui o
              comando (por exemplo, <code>npx skills add https://github.com/dono/repo --skill nome</code>), o link ou{" "}
              <b>dono/repositório</b>.
            </p>
            <TextField
              id={`${ids}-text`}
              label="Comando, link ou dono/repositório"
              type="text"
              value={text}
              maxLength={2000}
              spellCheck={false}
              autoComplete="off"
              placeholder="npx skills add dono/repositório --skill nome"
              hint="Só repositórios públicos. O Henduran não executa o comando: ele lê o texto e baixa sozinho só os arquivos de texto da pasta da skill."
              onChange={(e) => setText(e.target.value)}
            />
          </>
        ) : (
          <TextField
            id={`${ids}-path`}
            label="Caminho completo da pasta"
            type="text"
            value={text}
            maxLength={1024}
            spellCheck={false}
            autoComplete="off"
            placeholder="Por exemplo: D:\Skills\minha-skill"
            hint="Cole o caminho copiado do Explorador de Arquivos. O Henduran só lê a pasta e copia os arquivos de texto da skill."
            onChange={(e) => setText(e.target.value)}
          />
        )}
        {errorBox}
        <p className="visually-hidden" aria-live="polite">
          {notice}
        </p>
      </form>
    );
    actions = (
      <>
        {mode === "github" ? (
          <Button
            size="sm"
            variant="ghost"
            onClick={() =>
              void copyText(SKILLS_SH_URL).then(
                () => setNotice(`Endereço copiado: ${SKILLS_SH_URL}. Cole no navegador.`),
                () => setNotice(`Não foi possível copiar. O endereço é ${SKILLS_SH_URL}.`),
              )
            }
          >
            Copiar o endereço do skills.sh
          </Button>
        ) : null}
        <Button disabled={busy} onClick={close}>
          Cancelar
        </Button>
        <Button type="submit" form={`${ids}-form`} variant="primary" loading={busy}>
          {mode === "github" ? "Procurar skills no repositório" : "Procurar skills na pasta"}
        </Button>
      </>
    );
  } else if (step.kind === "list") {
    const { preview } = step;
    body = (
      <div className="mdl-confirm">
        <h3 ref={headingRef} tabIndex={-1} className="visually-hidden">
          {plural(preview.skills.length, "skill encontrada", "skills encontradas")}
        </h3>
        {preview.warning ? <p className="mdl-note mdl-note--warn">{preview.warning}</p> : null}
        {preview.missing.length ? (
          <p className="callout callout--warn">Não encontradas: {preview.missing.join(", ")}.</p>
        ) : null}
        {preview.skills.length ? (
          <ul className="card-list" aria-label="Skills encontradas">
            {preview.skills.map((item) => {
              const titleId = `${ids}-c-${item.path}`;
              const lic = skillLicense(item.license, item.license_source);
              return (
                <ListCard
                  key={item.path}
                  title={item.name}
                  titleId={titleId}
                  tags={item.adult ? <Badge tone="danger">+18</Badge> : null}
                  meta={
                    <>
                      {lic ?? <span className="mdl-note--warn">Sem licença informada</span>} · {item.path || "pasta raiz"}
                    </>
                  }
                  actions={
                    <Button
                      size="sm"
                      variant="primary"
                      aria-describedby={titleId}
                      onClick={() => {
                        setTrusted(false);
                        setError(null);
                        setStep({ kind: "review", preview, item });
                      }}
                    >
                      Ver conteúdo
                    </Button>
                  }
                >
                  {item.description ? <p className="mdl-note">{item.description}</p> : null}
                </ListCard>
              );
            })}
          </ul>
        ) : (
          <p className="hint">Nenhuma skill pôde ser lida (grandes demais ou não são texto).</p>
        )}
        {preview.more ? <p className="hint">E mais {plural(preview.more, "skill", "skills")} que não cabem na lista. Use --skill nome ou o link da pasta da skill.</p> : null}
        {preview.truncated ? <p className="hint">O repositório é grande e a lista de arquivos veio incompleta.</p> : null}
        {errorBox}
      </div>
    );
    actions = (
      <>
        <Button onClick={() => setStep({ kind: "input" })}>Voltar</Button>
        <Button onClick={close}>Cancelar</Button>
      </>
    );
  } else {
    const { preview, item } = step;
    const lic = skillLicense(item.license, item.license_source);
    const ignored = item.files.filter((f) => f.status === "ignorado");
    const origin =
      preview.source.kind === "github"
        ? `github.com/${preview.source.owner}/${preview.source.repo}${item.path ? `/${item.path}` : ""} · versão ${preview.source.commit.slice(0, 7)}`
        : `pasta ${preview.source.path}${item.path ? `\\${item.path.replace(/\//g, "\\")}` : ""}`;
    body = (
      <div className="mdl-confirm">
        <h3 ref={headingRef} tabIndex={-1} className="mdl-section__title mdl-skill-title">
          {item.name}
          {item.adult ? <Badge tone="danger">+18</Badge> : null}
        </h3>
        <p className="mdl-note">
          Origem: <code className="path">{origin}</code>
        </p>
        <p>
          Licença: {lic ? <b>{lic}</b> : <b className="mdl-note--warn">sem licença informada (confira o direito de uso)</b>}
        </p>
        {item.description ? <p className="mdl-note">{item.description}</p> : null}
        {preview.warning ? <p className="mdl-note mdl-note--warn">{preview.warning}</p> : null}
        <h4 className="mdl-skill-sub">Conteúdo (SKILL.md)</h4>
        <pre className="mdl-skill-md" tabIndex={0} aria-label="Conteúdo do SKILL.md">
          {item.skill_md}
        </pre>
        <h4 className="mdl-skill-sub">Arquivos</h4>
        <SkillFilesList files={item.files} />
        <p className="mdl-note">
          {plural(item.files.length - ignored.length, "arquivo de texto entra", "arquivos de texto entram")} (
          {fileSize(item.text_bytes)}).{" "}
          {ignored.length ? `${plural(ignored.length, "arquivo fica", "arquivos ficam")} de fora e nunca são executados.` : "Nenhum script encontrado."}
        </p>
        {item.exists ? (
          <p className="callout callout--warn">Já existe uma skill importada com este nome. Remova-a antes de importar de novo.</p>
        ) : null}
        <p className="callout callout--warn">
          Skills são instruções para o Narrador e podem mudar o que ele escreve. Leia o conteúdo. A skill entra desativada.
        </p>
        <label className="check">
          <input type="checkbox" checked={trusted} onChange={(e) => setTrusted(e.target.checked)} />
          Li o conteúdo e confio nesta fonte
        </label>
        {errorBox}
      </div>
    );
    actions = (
      <>
        {preview.skills.length > 1 ? (
          <Button disabled={busy} onClick={() => setStep({ kind: "list", preview })}>
            Voltar
          </Button>
        ) : (
          <Button disabled={busy} onClick={() => setStep({ kind: "input" })}>
            Voltar
          </Button>
        )}
        <Button disabled={busy} onClick={close}>
          Cancelar
        </Button>
        <Button variant="primary" loading={busy} disabled={!trusted || item.exists} onClick={() => void doImport(preview, item)}>
          Importar
        </Button>
      </>
    );
  }

  return (
    <Dialog
      open={request !== null}
      title={title}
      size="wide"
      onClose={close}
      dismissible={!busy}
      {...(returnFocusRef ? { returnFocusRef } : {})}
      actions={actions}
    >
      {body}
    </Dialog>
  );
}

/** Tamanho de arquivo para exibir (zero também é um tamanho válido aqui). */
export function fileSize(bytes: number): string {
  return bytes > 0 ? formatBytes(bytes) : "0 B";
}

/** Lista de arquivos de uma skill, com o motivo de cada ignorado ("ignorado: nunca é executado"). */
export function SkillFilesList({ files }: { files: { path: string; size: number; status: string; reason: string | null }[] }) {
  return (
    <ul className="mdl-skill-files" aria-label="Arquivos da skill">
      {files.map((f) => (
        <li key={f.path}>
          <code className="path">{f.path}</code> <span className="mdl-note">({fileSize(f.size)})</span>
          {f.status === "ignorado" ? (
            <>
              {" "}
              <Badge tone={f.reason?.includes("executado") ? "danger" : "warn"}>{f.reason ?? "ignorado"}</Badge>
            </>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
