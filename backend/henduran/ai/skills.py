"""Skills do Narrador: pastas com ``SKILL.md`` (frontmatter YAML + instruções em texto).

Origem: ``CODED-Xavier/Caliope``, ``backend/app/skills.py``, commit ``3ba3dd2`` (o arquivo e o
acervo ``backend/skills`` são idênticos aos do commit ``1cab9e0`` citado na auditoria).
Uso autorizado pelo autor (ver ``docs/main/auditoria-caliope.md``). Reescrito, não copiado.

Adaptações para o Henduran:

- Sem ``Database``, ``llm``, embeddings, BM25 nem ``suggest``/``attached``: a escolha das skills
  **por Cena** (ADR-078, item 7) e o uso no prompt do Narrador ficam para depois. Aqui o jogador só
  define a **disponibilidade** (ativar/desativar), guardada em ``henduran.settings``
  (``skills_enabled``). Nenhuma skill é ativada sozinha: todas começam desativadas.
- Duas origens: o **acervo do sistema** (as 520 pastas do Caliope, sem alteração, em
  ``henduran/data/skills/caliope``, só leitura) e as **importadas** (``<dados>/skills``). Só as
  importadas podem ser removidas.
- **Scripts e executáveis nunca são abertos nem executados.** Na lista de arquivos aparecem como
  "ignorado: nunca é executado". Na importação, só arquivos de texto entram (lista de extensões
  aceitas); o resto é listado como ignorado e não é baixado nem copiado.
- Sem ``.zip`` e sem ``codeload``: a importação do GitHub lê a árvore do repositório pela API
  (fixada no commit), procura ``SKILL.md`` no raiz e em ``skills/`` (até 3 níveis, como o
  ``vercel-labs/skills``) e baixa só os arquivos de texto da pasta escolhida, de
  ``raw.githubusercontent.com``. Redirecionamentos só para o mesmo host, em ``https``.
- Aceita o comando do skills.sh colado (``npx skills add <fonte> --skill <nome>``), o link do
  GitHub ou ``dono/repositório``; o texto é só lido, **nunca executado**.
- Importar exige a confirmação "Li o conteúdo e confio nesta fonte" e confere que o ``SKILL.md``
  baixado é o mesmo mostrado na prévia (SHA-256). A skill importada **entra desativada**.
- Licença derivada da skill (frontmatter ``license``, arquivo ``LICENSE`` da pasta ou, no
  GitHub, a licença do repositório); sem nenhuma, a interface avisa "sem licença informada".
- Etiqueta **+18** derivada dos metadados (``nsfw``, ``adult``, ``rating``) ou, sem eles, de
  palavras do nome, da descrição e das etiquetas (heurística provisória; o filtro é só visual).
- Frontmatter lido por um analisador mínimo e tolerante (sem PyYAML, que o serviço não usa).
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import posixpath
import re
import secrets
import shlex
import shutil
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from henduran.ai.modelhub import inside, safe_segment
from henduran.paths import DataPaths
from henduran.settings import SettingsStore

log = logging.getLogger("henduran.skills")

SOURCE_SYSTEM = "sistema"
SOURCE_IMPORTED = "importada"
SOURCES = (SOURCE_SYSTEM, SOURCE_IMPORTED)

SYSTEM_SKILLS_DIR = Path(__file__).resolve().parent.parent / "data" / "skills" / "caliope"
CALIOPE_REPO = "CODED-Xavier/Caliope"
CALIOPE_COMMIT = "3ba3dd29600ea43b8fc4d590262411492c835598"

# Cada Cena usa até 3 skills ativas ao mesmo tempo (ADR-078, item 7). Nesta tela é só o aviso.
MAX_ACTIVE_PER_SCENE = 3

# PROVISÓRIO (proposta, a aprovar): tetos por skill importada. O maior SKILL.md do acervo tem
# ~42 KB e a skill com mais arquivos tem 31.
MAX_SKILL_MD_BYTES = 64 * 1024
MAX_TEXT_FILE_BYTES = 256 * 1024
MAX_SKILL_BYTES = 1024 * 1024
MAX_SKILL_FILES = 100
# PROVISÓRIO: limites da prévia e do download do GitHub.
MAX_FOUND = 30
MAX_PREVIEW_BYTES = 2 * 1024 * 1024
MAX_API_BYTES = 8 * 1024 * 1024
MAX_TREE_ENTRIES = 100_000
MAX_COMMAND_CHARS = 2000
GITHUB_TIMEOUT = 20.0
MAX_REDIRECTS = 3
# PROVISÓRIO: limites da leitura de pastas locais.
MAX_WALK_ENTRIES = 5000
MAX_WALK_DEPTH = 8
DISCOVERY_DEPTH = 3
MAX_LICENSE_PEEK = 4096
MAX_ENABLED = 2000
DESCRIPTION_MAX = 600

USER_AGENT = "Henduran"
GITHUB_API = "https://api.github.com"
GITHUB_API_HOST = "api.github.com"
GITHUB_RAW = "https://raw.githubusercontent.com"
GITHUB_RAW_HOST = "raw.githubusercontent.com"

NARRATION_WARNING = (
    "Muitas skills do skills.sh foram feitas para programar e podem não servir para narração."
)

TEXT_EXTENSIONS = frozenset({".md", ".markdown", ".txt", ".json", ".yaml", ".yml", ".csv", ".tsv"})
TEXT_NAMES = frozenset({"license", "licence", "copying", "notice", "authors", "readme"})
SCRIPT_EXTENSIONS = frozenset({
    ".py", ".pyw", ".pyc", ".pyo", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".sh", ".bash", ".zsh",
    ".fish", ".ps1", ".psm1", ".psd1", ".bat", ".cmd", ".exe", ".dll", ".com", ".msi", ".scr", ".vbs",
    ".vbe", ".wsf", ".wsh", ".jar", ".rb", ".pl", ".php", ".lua", ".luau", ".go", ".gd", ".rs", ".c",
    ".cc", ".cpp", ".h", ".hpp", ".cs", ".java", ".kt", ".swift", ".r", ".jl", ".html", ".htm", ".hta",
    ".lnk", ".reg", ".appimage", ".bin", ".so", ".dylib", ".wasm", ".ipynb", ".applescript", ".scpt",
})
REASON_TEXT = {
    "script": "ignorado: nunca é executado",
    "tipo": "ignorado: não é um arquivo de texto aceito",
    "grande": "ignorado: grande demais",
    "limite": "ignorado: passou do limite de arquivos ou de tamanho da skill",
    "link": "ignorado: atalho ou link",
}

_FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)(.*)\Z", re.S)
_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_.-]*)\s*:(?:\s+(.*)|\s*)$")
_OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
_REPO = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_REF = re.compile(r"^[A-Za-z0-9._/-]{1,200}$")
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_ID = re.compile(r"^(sistema|importada)/([A-Za-z0-9][A-Za-z0-9._+-]{0,199})$")
# PROVISÓRIO: palavras que marcam conteúdo adulto no nome, na descrição ou nas etiquetas.
_ADULT = re.compile(
    r"\b(smut|nsfw|erotic|erotica|sex|sexual|sexually|sexy|porn|pornographic|kink|kinks|kinky|fetish|"
    r"fetishes|bdsm|orgasm|orgasms|arousal|nude|nudity|lewd|hentai|18\+)(?![\w+])",
    re.I,
)
_LICENSE_PATTERNS = (
    (re.compile(r"\bMIT License\b", re.I), "MIT"),
    (re.compile(r"\bISC License\b", re.I), "ISC"),
    (re.compile(r"\bApache License\b.*?\b2\.0\b", re.I | re.S), "Apache-2.0"),
    (re.compile(r"\bGNU AFFERO GENERAL PUBLIC LICENSE\b", re.I), "AGPL"),
    (re.compile(r"\bGNU LESSER GENERAL PUBLIC LICENSE\b", re.I), "LGPL"),
    (re.compile(r"\bGNU GENERAL PUBLIC LICENSE\b", re.I), "GPL"),
    (re.compile(r"\bMozilla Public License\b", re.I), "MPL-2.0"),
    (re.compile(r"\bBSD\b.*\bLicense\b", re.I), "BSD"),
    (re.compile(r"\bCreative Commons\b|\bCC[- ]BY\b", re.I), "Creative Commons"),
    (re.compile(r"\bunlicense\b|public domain", re.I), "Unlicense"),
)


class SkillError(RuntimeError):
    """Falha do gerenciador de skills, com ``code`` estável para a interface."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------ frontmatter
def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            out = json.loads(value)
            return out if isinstance(out, str) else value[1:-1]
        except ValueError:
            return value[1:-1]
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    if " #" in value:
        value = value.split(" #", 1)[0].rstrip()
    return value


def _scalar(value: str) -> Any:
    text = _unquote(value)
    if value.strip()[:1] in ('"', "'"):
        return text
    low = text.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if text.startswith("[") and text.endswith("]"):
        return [_unquote(x) for x in text[1:-1].split(",") if x.strip()]
    return text


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _parse_block(lines: list[str]) -> dict:
    """Subconjunto tolerante de YAML: chaves, textos (também ``>`` e ``|``), listas e um nível de mapa."""
    out: dict[str, Any] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#") or _indent(line) > 0:
            i += 1
            continue
        match = _KEY.match(line)
        if not match:
            i += 1
            continue
        key, raw = match.group(1), (match.group(2) or "").strip()
        j = i + 1
        child: list[str] = []
        while j < len(lines) and (not lines[j].strip() or _indent(lines[j]) > 0):
            child.append(lines[j])
            j += 1
        while child and not child[-1].strip():
            child.pop()
        if raw[:1] in (">", "|"):
            body = [c.strip() for c in child]
            out[key] = (" ".join(x for x in body if x) if raw[0] == ">" else "\n".join(body)).strip()
        elif raw:
            extra = " ".join(c.strip() for c in child if c.strip())
            out[key] = _scalar(f"{raw} {extra}" if extra and raw[:1] not in ('"', "'") else raw)
        elif child:
            base = min(_indent(c) for c in child if c.strip())
            dedented = [c[base:] if c.strip() else "" for c in child]
            if dedented[0].startswith("- ") or dedented[0] == "-":
                items: list[Any] = []
                for c in dedented:
                    if c.startswith("- "):
                        items.append(_scalar(c[2:]))
                out[key] = items
            else:
                out[key] = _parse_block(dedented)
        else:
            out[key] = ""
        i = j
    return out


def parse_skill_md(text: str) -> tuple[dict, str]:
    """``(metadados, corpo)`` de um ``SKILL.md``. Frontmatter inválido vira metadados vazios."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    match = _FRONTMATTER.match(text)
    if not match:
        return {}, text.strip()
    raw, body = match.groups()
    try:
        meta = _parse_block(raw.split("\n"))
    except Exception:  # noqa: BLE001 — frontmatter estranho não derruba a lista
        meta = {}
    return meta, body.strip()


def _text(value: Any, limit: int = 200) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


def _meta_get(meta: dict, key: str) -> Any:
    if key in meta:
        return meta[key]
    nested = meta.get("metadata")
    return nested.get(key) if isinstance(nested, dict) else None


def _tags(meta: dict) -> list[str]:
    raw = _meta_get(meta, "tags")
    if isinstance(raw, str):
        raw = [t for t in raw.split(",")]
    return [t for t in (_text(x, 40) for x in raw) if t][:20] if isinstance(raw, list) else []


def is_adult(meta: dict, name: str, description: str) -> bool:
    """Etiqueta +18: metadados explícitos ou, sem eles, palavras do nome, da descrição e das etiquetas."""
    for key in ("nsfw", "adult"):
        value = _meta_get(meta, key)
        if value is True or (isinstance(value, str) and value.lower() in ("true", "yes", "1")):
            return True
    rating = _text(_meta_get(meta, "rating"), 40).lower()
    if rating in ("adult", "explicit", "nsfw", "18+", "mature"):
        return True
    tags = " ".join(_tags(meta))
    return bool(_ADULT.search(f"{name} {description} {tags}".replace("-", " ")))


def detect_license_text(text: str) -> str | None:
    head = text[:MAX_LICENSE_PEEK]
    for pattern, name in _LICENSE_PATTERNS:
        if pattern.search(head):
            return name
    return "ver o arquivo de licença" if head.strip() else None


def _is_license_file(rel: str) -> bool:
    name = posixpath.basename(rel).lower()
    return "/" not in rel and (name.startswith(("license", "licence")) or name in ("copying", "copying.md", "copying.txt"))


# ------------------------------------------------------------------ arquivos
def classify(rel: str, size: int, *, executable: bool = False, link: bool = False, limits: bool = True) -> tuple[str, str | None]:
    """``("texto", None)`` ou ``("ignorado", motivo)`` para um arquivo da skill (caminho relativo, ``/``)."""
    name = posixpath.basename(rel)
    low = name.lower()
    ext = posixpath.splitext(low)[1]
    if link:
        return "ignorado", "link"
    if ext in SCRIPT_EXTENSIONS or executable:
        return "ignorado", "script"
    if not (ext in TEXT_EXTENSIONS or (not ext and low in TEXT_NAMES) or low.startswith(("license", "licence"))):
        return "ignorado", "tipo"
    if limits:
        cap = MAX_SKILL_MD_BYTES if rel == "SKILL.md" else MAX_TEXT_FILE_BYTES
        if size > cap:
            return "ignorado", "grande"
    return "texto", None


def _file_entry(rel: str, size: int, status: str, reason: str | None) -> dict:
    return {"path": rel, "size": size, "status": status, "reason": REASON_TEXT.get(reason or "", None)}


def apply_limits(files: list[dict]) -> list[dict]:
    """Marca como ``limite`` os arquivos de texto além de ``MAX_SKILL_FILES`` ou ``MAX_SKILL_BYTES``.

    O ``SKILL.md`` vem primeiro e nunca é cortado aqui (seu teto é ``MAX_SKILL_MD_BYTES``).
    """
    ordered = sorted(files, key=lambda f: (f["path"] != "SKILL.md", f["path"].lower()))
    count = total = 0
    for item in ordered:
        if item["status"] != "texto":
            continue
        if item["path"] != "SKILL.md" and (count + 1 > MAX_SKILL_FILES or total + item["size"] > MAX_SKILL_BYTES):
            item["status"], item["reason"] = "ignorado", REASON_TEXT["limite"]
            continue
        count += 1
        total += item["size"]
    return ordered


def _decode_text(data: bytes) -> str | None:
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _walk(root: Path, *, max_depth: int = MAX_WALK_DEPTH) -> tuple[list[tuple[str, int, bool]], bool]:
    """Arquivos sob ``root`` como ``(relativo, tamanho, é_link)``, sem seguir links nem junções. Só ``stat``."""
    out: list[tuple[str, int, bool]] = []
    truncated = False
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack:
        folder, depth = stack.pop()
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError:
            continue
        for entry in entries:
            if len(out) >= MAX_WALK_ENTRIES:
                return out, True
            rel = Path(entry.path).relative_to(root).as_posix()
            try:
                is_link = entry.is_symlink() or Path(entry.path).is_junction()
                if is_link:
                    out.append((rel, 0, True))
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if entry.name == ".git":
                        continue
                    if depth + 1 < max_depth:
                        stack.append((Path(entry.path), depth + 1))
                    else:
                        truncated = True
                    continue
                if entry.is_file(follow_symlinks=False):
                    out.append((rel, entry.stat(follow_symlinks=False).st_size, False))
            except OSError:
                continue
    out.sort(key=lambda t: t[0].lower())
    return out, truncated


def _dest_name(raw: str) -> str:
    """Nome de pasta seguro para uma skill importada."""
    name = re.sub(r"[^A-Za-z0-9._+-]+", "-", raw or "").strip("-._")[:80].strip("-._")
    if not name or not safe_segment(name):
        name = "skill"
    return name


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256_text(text_bytes: bytes) -> str:
    return hashlib.sha256(text_bytes).hexdigest()


# ------------------------------------------------------------------ comando colado
@dataclass
class SourceRef:
    owner: str
    repo: str
    ref: str | None = None
    path: str = ""
    skills: list[str] = field(default_factory=list)

    @property
    def full(self) -> str:
        return f"{self.owner}/{self.repo}"

    def to_dict(self) -> dict:
        return {"owner": self.owner, "repo": self.repo, "ref": self.ref, "path": self.path, "skills": list(self.skills)}


_VALUE_OPTIONS = {"-a", "--agent", "--rename"}
_GITHUB_URL = re.compile(
    r"^(?:https?://)?(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+?)(?:\.git)?"
    r"(?:/(?:tree|blob)/([^/\s#?]+)(?:/([^\s#?]*))?)?/?(?:[#?]\S*)?$",
    re.I,
)
_SKILLS_SH_URL = re.compile(r"^(?:https?://)?(?:www\.)?skills\.sh/([^/\s]+)/([^/\s#?]+)(?:/([^/\s#?]+))?/?(?:[#?]\S*)?$", re.I)
_SSH_URL = re.compile(r"^git@github\.com:([^/\s]+)/([^/\s]+?)(?:\.git)?$", re.I)
_SHORTHAND = re.compile(r"^([^/\s@:]+)/([^/\s@:]+)(?:@(\S+))?$")


def _bad(message: str) -> SkillError:
    return SkillError(message, "comando_invalido")


def _clean_path(raw: str | None) -> str:
    if not raw:
        return ""
    parts = [p for p in raw.strip("/").split("/") if p]
    if parts and parts[-1] == "SKILL.md":
        parts = parts[:-1]
    for part in parts:
        if part in (".", "..") or "\\" in part or len(part) > 200 or not safe_segment(part.lstrip(".") or "x"):
            raise _bad("O caminho da pasta da skill no link não é válido.")
    return "/".join(parts)


def _check_repo(owner: str, repo: str) -> tuple[str, str]:
    if not _OWNER.match(owner or "") or not _REPO.match(repo or "") or repo in (".", ".."):
        raise SkillError("Nome de repositório inválido. Use o formato dono/repositório.", "repo_invalido")
    return owner, repo


def _check_ref(ref: str | None) -> str | None:
    if ref is None:
        return None
    if not _REF.match(ref) or ".." in ref or ref.startswith("/") or ref.endswith("/"):
        raise _bad("A versão (branch, tag ou commit) indicada não é válida.")
    return ref


def _looks_like_ref(value: str) -> bool:
    return bool(_HEX40.match(value.lower()) or re.match(r"^v?\d+(\.\d+)*([-.][A-Za-z0-9]+)?$", value))


def parse_source(text: str) -> SourceRef:
    """Lê o comando do skills.sh, o link do GitHub ou ``dono/repositório``. **Nada é executado.**

    Formatos (README e ``docs/commands.md`` do ``vercel-labs/skills``): ``npx skills add <fonte>``
    com ``--skill``/``-s`` (um ou mais nomes, ``'*'`` = todas) e ``--all``; a fonte pode ser
    ``dono/repo``, ``dono/repo@skill`` (ou ``@versão``), ``https://github.com/dono/repo``,
    ``.../tree/<ref>/<pasta>``, ``git@github.com:dono/repo.git`` ou ``https://skills.sh/dono/repo/skill``.
    Outros hosts e caminhos locais são recusados (só GitHub público nesta fase).
    """
    raw = (text or "").strip()
    if not raw:
        raise _bad("Cole o comando do skills.sh, o link do GitHub ou dono/repositório.")
    if len(raw) > MAX_COMMAND_CHARS or "\x00" in raw:
        raise _bad("O texto colado é longo demais.")
    raw = " ".join(raw.replace("\\\n", " ").split())
    try:
        tokens = shlex.split(raw, posix=True)
    except ValueError as exc:
        raise _bad("Não entendi o texto colado (aspas sem fechar?).") from exc
    if tokens and tokens[0].lower() in ("$", ">"):
        tokens = tokens[1:]
    if tokens and tokens[0].lower() in ("npx", "pnpx", "bunx", "pnpm", "yarn", "bun"):
        tokens = tokens[1:]
        while tokens and tokens[0].lower() in ("-y", "--yes", "dlx", "exec"):
            tokens = tokens[1:]
        if not tokens or not re.match(r"^skills(@\S+)?$", tokens[0], re.I):
            raise _bad("Este comando não é do skills.sh (esperado: npx skills add …).")
        tokens = tokens[1:]
        if not tokens or tokens[0].lower() not in ("add", "a", "install", "i"):
            raise _bad("Só o comando de adicionar é aceito (npx skills add …).")
        tokens = tokens[1:]
    elif tokens and re.match(r"^skills(@\S+)?$", tokens[0], re.I) and len(tokens) > 1 and tokens[1].lower() == "add":
        tokens = tokens[2:]

    positional: list[str] = []
    skills: list[str] = []
    all_skills = False
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("-s", "--skill") or tok.startswith("--skill="):
            values: list[str] = []
            if tok.startswith("--skill="):
                values.append(tok.split("=", 1)[1])
            else:
                while i + 1 < len(tokens) and not tokens[i + 1].startswith("-"):
                    i += 1
                    values.append(tokens[i])
            if not values:
                raise _bad("Faltou o nome da skill depois de --skill.")
            for value in values:
                if value == "*":
                    all_skills = True
                elif value.strip():
                    skills.append(value.strip()[:100])
        elif tok == "--all":
            all_skills = True
        elif tok in _VALUE_OPTIONS:
            while i + 1 < len(tokens) and not tokens[i + 1].startswith("-"):
                i += 1
        elif tok.startswith("-"):
            pass  # -g, -y, --copy, --list, --full-depth… não mudam o que é baixado
        else:
            positional.append(tok)
        i += 1
    if not positional:
        raise _bad("Não encontrei o repositório no texto colado.")
    source = positional[0]

    owner = repo = ""
    ref: str | None = None
    path = ""
    at_value: str | None = None
    if m := _GITHUB_URL.match(source):
        owner, repo, ref, path = m.group(1), m.group(2), m.group(3), _clean_path(m.group(4))
    elif m := _SKILLS_SH_URL.match(source):
        owner, repo = m.group(1), m.group(2)
        if m.group(3):
            skills.append(m.group(3))
    elif m := _SSH_URL.match(source):
        owner, repo = m.group(1), m.group(2)
    elif "://" in source or source.startswith(("git@", "./", "../", "/", "~")) or re.match(r"^[A-Za-z]:[\\/]", source):
        raise _bad("Só repositórios públicos do GitHub são aceitos (github.com/dono/repositório).")
    elif m := _SHORTHAND.match(source):
        owner, repo, at_value = m.group(1), m.group(2), m.group(3)
    else:
        raise _bad("Use o comando do skills.sh, um link do GitHub ou dono/repositório.")
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    _check_repo(owner, repo)
    if at_value:
        # ``dono/repo@x``: com --skill, x é a versão; sem --skill, é o nome da skill (a não ser que pareça versão).
        if skills or all_skills or _looks_like_ref(at_value):
            ref = at_value
        else:
            skills.append(at_value[:100])
    if all_skills:
        skills = []
    seen: list[str] = []
    for name in skills:
        if name.lower() not in [s.lower() for s in seen]:
            seen.append(name)
    return SourceRef(owner=owner, repo=repo, ref=_check_ref(ref), path=path, skills=seen)


# ------------------------------------------------------------------ descoberta
def discover_skill_dirs(skill_md_dirs: set[str], base: str = "") -> list[str]:
    """Pastas com ``SKILL.md``: o raiz e ``skills/`` até 3 níveis (ou só ``base``, vinda do link).

    Um ``SKILL.md`` mais raso esconde os de dentro da mesma pasta (como no ``vercel-labs/skills``).
    """
    def within(container: str, min_depth: int) -> list[str]:
        prefix = f"{container}/" if container else ""
        found = []
        for d in skill_md_dirs:
            if container and d == container:
                depth = 0
            elif not prefix or d.startswith(prefix):
                depth = len(d[len(prefix):].split("/")) if d[len(prefix):] else 0
            else:
                continue
            if min_depth <= depth <= DISCOVERY_DEPTH:
                found.append(d)
        found.sort(key=lambda d: (d.count("/"), d))
        kept: list[str] = []
        for d in found:
            if not any(d.startswith(f"{k}/") for k in kept):
                kept.append(d)
        return kept

    if base:
        if base in skill_md_dirs:
            return [base]
        return sorted(within(base, 1))
    out = [""] if "" in skill_md_dirs else []
    out += within("skills", 1)
    return sorted(set(out), key=lambda d: (d != "", d))


# ------------------------------------------------------------------ HTTP (GitHub)
class GitHubClient:
    """Cliente mínimo do GitHub (API e ``raw``), com redirecionamentos conferidos e limite de bytes."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None, *, timeout: float = GITHUB_TIMEOUT) -> None:
        self._transport = transport
        self._timeout = timeout

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=self._transport,
            follow_redirects=False,
            timeout=httpx.Timeout(self._timeout),
            headers={"User-Agent": USER_AGENT},
        )

    @staticmethod
    def _check(url: httpx.URL, host: str) -> None:
        if url.scheme != "https" or (url.host or "").lower() != host or url.userinfo or url.port not in (None, 443):
            raise SkillError("O GitHub redirecionou para um endereço inesperado; nada foi baixado.", "destino_inesperado")

    @staticmethod
    def raise_for(resp: httpx.Response) -> None:
        code = resp.status_code
        if 200 <= code < 300:
            return
        if code == 429 or (code == 403 and resp.headers.get("x-ratelimit-remaining") == "0"):
            reset = resp.headers.get("x-ratelimit-reset", "")
            extra = " Tente de novo em alguns minutos."
            if reset.isdigit():
                when = datetime.fromtimestamp(int(reset)).strftime("%H:%M")
                extra = f" Tente de novo depois das {when}."
            raise SkillError("O GitHub limitou as consultas deste PC (sem login são 60 por hora)." + extra, "limite_requisicoes")
        if code == 404:
            raise SkillError("Não encontrado no GitHub: o repositório não existe, é privado ou o caminho mudou.", "nao_encontrado")
        if code in (401, 403, 451):
            raise SkillError("O GitHub recusou o acesso a este repositório.", "restrito")
        raise SkillError(f"O GitHub respondeu com erro ({code}). Tente de novo mais tarde.", "rede")

    async def _fetch(self, url: str, host: str, max_bytes: int, accept: str | None = None) -> bytes:
        target = httpx.URL(url)
        headers = {"Accept": accept} if accept else {}
        async with self._client() as client:
            for _ in range(MAX_REDIRECTS + 1):
                self._check(target, host)
                try:
                    resp = await client.send(client.build_request("GET", target, headers=headers), stream=True)
                except httpx.TransportError as exc:
                    raise SkillError("Não foi possível falar com o GitHub. Verifique a internet e tente de novo.", "rede") from exc
                try:
                    if resp.status_code in (301, 302, 303, 307, 308) and "location" in resp.headers:
                        target = resp.url.join(resp.headers["location"])
                        continue
                    self.raise_for(resp)
                    declared = resp.headers.get("content-length", "")
                    if declared.isdigit() and int(declared) > max_bytes:
                        raise SkillError("O arquivo é maior que o limite aceito.", "grande_demais")
                    data = bytearray()
                    try:
                        async for chunk in resp.aiter_bytes():
                            data += chunk
                            if len(data) > max_bytes:
                                raise SkillError("O arquivo é maior que o limite aceito.", "grande_demais")
                    except httpx.TransportError as exc:
                        raise SkillError("A conexão com o GitHub caiu. Tente de novo.", "rede") from exc
                    return bytes(data)
                finally:
                    await resp.aclose()
        raise SkillError("O GitHub redirecionou vezes demais.", "destino_inesperado")

    async def get_json(self, path: str) -> Any:
        data = await self._fetch(f"{GITHUB_API}{path}", GITHUB_API_HOST, MAX_API_BYTES, "application/vnd.github+json")
        try:
            return json.loads(data)
        except ValueError as exc:
            raise SkillError("O GitHub devolveu uma resposta inválida.", "resposta_invalida") from exc

    async def get_raw(self, owner: str, repo: str, commit: str, rel: str, max_bytes: int) -> bytes:
        quoted = "/".join(quote(p, safe="") for p in rel.split("/"))
        return await self._fetch(f"{GITHUB_RAW}/{owner}/{repo}/{commit}/{quoted}", GITHUB_RAW_HOST, max_bytes)


# ------------------------------------------------------------------ registros
@dataclass
class Skill:
    id: str
    source: str
    folder: str
    path: Path
    name: str
    description: str
    meta: dict
    adult: bool
    license: str | None
    license_source: str | None
    md_size: int
    md_sha256: str
    readable: bool
    origin: dict

    def summary(self, enabled: bool) -> dict:
        return {
            "id": self.id, "source": self.source, "folder": self.folder, "name": self.name,
            "description": self.description, "license": self.license, "license_source": self.license_source,
            "adult": self.adult, "enabled": enabled, "tags": _tags(self.meta), "origin": self.origin,
            "size": self.md_size, "readable": self.readable,
        }


def _license_of_local(folder: Path, meta: dict) -> tuple[str | None, str | None]:
    declared = _text(_meta_get(meta, "license"), 80)
    if declared:
        return declared, "skill"
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return None, None
    for name in names:
        if not _is_license_file(name):
            continue
        path = folder / name
        try:
            if path.is_symlink() or not path.is_file():
                continue
            with open(path, "rb") as fh:
                head = _decode_text(fh.read(MAX_LICENSE_PEEK))
        except OSError:
            continue
        if head:
            found = detect_license_text(head)
            if found:
                return found, "arquivo"
    return None, None


def _read_local_skill(folder: Path, source: str, origin: dict) -> Skill | None:
    md = folder / "SKILL.md"
    try:
        if md.is_symlink() or not md.is_file():
            return None
        size = md.stat().st_size
    except OSError:
        return None
    text: str | None = None
    raw = b""
    if size <= MAX_SKILL_MD_BYTES:
        try:
            raw = md.read_bytes()
        except OSError:
            return None
        text = _decode_text(raw)
    meta, _body = parse_skill_md(text) if text is not None else ({}, "")
    name = _text(meta.get("name"), 120) or folder.name
    description = _text(meta.get("description"), DESCRIPTION_MAX)
    license_, license_source = _license_of_local(folder, meta)
    repo_license = origin.get("repo_license") if isinstance(origin, dict) else None
    if not license_ and isinstance(repo_license, str) and repo_license:
        license_, license_source = repo_license[:80], "repositorio"
    return Skill(
        id=f"{source}/{folder.name}", source=source, folder=folder.name, path=folder, name=name,
        description=description, meta=meta, adult=is_adult(meta, name, _text(meta.get("description"), 5000)), license=license_,
        license_source=license_source, md_size=size, md_sha256=_sha256_text(raw) if text is not None else "",
        readable=text is not None, origin=origin,
    )


SYSTEM_ORIGIN = {"kind": "caliope", "repo": CALIOPE_REPO, "commit": CALIOPE_COMMIT}


class SkillManager:
    """Acervo do sistema (só leitura) e skills importadas (``<dados>/skills``)."""

    def __init__(
        self,
        paths: DataPaths,
        settings: SettingsStore,
        *,
        system_dir: Path = SYSTEM_SKILLS_DIR,
        client: GitHubClient | None = None,
    ) -> None:
        self.paths = paths
        self.settings = settings
        self.system_dir = Path(system_dir)
        self.client = client or GitHubClient()
        self._system: dict[str, Skill] | None = None
        self._system_lock = threading.Lock()
        self._import_lock = asyncio.Lock()
        self._write_lock = threading.Lock()

    # ---- pastas
    @property
    def imported_dir(self) -> Path:
        return self.paths.skills_dir

    def _sidecar(self, folder: str) -> Path:
        return self.imported_dir / f"{folder}.henduran.json"

    # ---- leitura
    def _system_skills(self) -> dict[str, Skill]:
        with self._system_lock:
            if self._system is None:
                found: dict[str, Skill] = {}
                try:
                    names = sorted(os.listdir(self.system_dir))
                except OSError:
                    names = []
                for name in names:
                    if not safe_segment(name):
                        continue
                    skill = _read_local_skill(self.system_dir / name, SOURCE_SYSTEM, dict(SYSTEM_ORIGIN))
                    if skill is not None:
                        found[skill.id] = skill
                self._system = found
            return self._system

    def _read_origin(self, folder: str) -> dict:
        try:
            data = json.loads(self._sidecar(folder).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"kind": "desconhecida"}
        return data if isinstance(data, dict) else {"kind": "desconhecida"}

    def _imported_skills(self) -> dict[str, Skill]:
        found: dict[str, Skill] = {}
        root = self.imported_dir
        try:
            names = sorted(os.listdir(root))
        except OSError:
            return found
        for name in names:
            path = root / name
            if name.startswith(".") or not safe_segment(name):
                continue
            try:
                if path.is_symlink() or path.is_junction() or not path.is_dir():
                    continue
            except OSError:
                continue
            skill = _read_local_skill(path, SOURCE_IMPORTED, self._read_origin(name))
            if skill is not None:
                found[skill.id] = skill
        return found

    def _all(self) -> dict[str, Skill]:
        return {**self._system_skills(), **self._imported_skills()}

    def _enabled(self) -> list[str]:
        return list(self.settings.get("skills_enabled"))

    def list(self) -> dict:
        enabled = set(self._enabled())
        skills = sorted(self._all().values(), key=lambda s: (s.source != SOURCE_IMPORTED, s.name.lower(), s.id))
        items = [s.summary(s.id in enabled) for s in skills]
        active = sum(1 for s in items if s["enabled"])
        return {
            "skills": items,
            "counts": {
                "total": len(items),
                "active": active,
                "system": sum(1 for s in items if s["source"] == SOURCE_SYSTEM),
                "imported": sum(1 for s in items if s["source"] == SOURCE_IMPORTED),
                "adult": sum(1 for s in items if s["adult"]),
            },
            "max_active": MAX_ACTIVE_PER_SCENE,
        }

    def _get(self, skill_id: str) -> Skill:
        match = _ID.match(skill_id or "")
        if not match:
            raise SkillError("Identificador de skill inválido.", "skill_invalida")
        if match.group(1) == SOURCE_SYSTEM:
            skill = self._system_skills().get(skill_id)
        else:
            skill = self._imported_skills().get(skill_id)
        if skill is None:
            raise SkillError("Skill não encontrada.", "skill_nao_encontrada")
        return skill

    def detail(self, skill_id: str) -> dict:
        """Detalhes: licença, origem, versão, o ``SKILL.md`` e a lista de arquivos (scripts nunca são abertos)."""
        skill = self._get(skill_id)
        out = skill.summary(skill.id in set(self._enabled()))
        text = ""
        if skill.readable:
            try:
                text = _decode_text((skill.path / "SKILL.md").read_bytes()) or ""
            except OSError:
                text = ""
        files, truncated = _walk(skill.path)
        listing = []
        for rel, size, link in files:
            status, reason = classify(rel, size, link=link, limits=False)
            listing.append(_file_entry(rel, size, status, reason))
        if skill.source == SOURCE_IMPORTED:
            # Os arquivos ignorados na importação não estão no disco; vêm do registro de origem.
            for item in skill.origin.get("ignored") or []:
                if isinstance(item, dict) and isinstance(item.get("path"), str):
                    listing.append({
                        "path": item["path"][:300], "size": int(item.get("size") or 0), "status": "ignorado",
                        "reason": _text(item.get("reason"), 120) or REASON_TEXT["tipo"], "absent": True,
                    })
        listing.sort(key=lambda f: (f["path"] != "SKILL.md", f["path"].lower()))
        out.update({
            "skill_md": text,
            "files": listing,
            "files_truncated": truncated,
            "version": _text(_meta_get(skill.meta, "version"), 40) or None,
            "author": _text(_meta_get(skill.meta, "author"), 120) or None,
            "homepage": _text(_meta_get(skill.meta, "homepage"), 300) or None,
            "removable": skill.source == SOURCE_IMPORTED,
        })
        if not skill.readable:
            out["warning"] = "O SKILL.md desta skill é grande demais ou não é texto; ele não é lido."
        return out

    # ---- escrita
    def set_enabled(self, skill_id: str, enabled: bool) -> dict:
        """Ativa ou desativa (disponibilidade). Passar de ``MAX_ACTIVE_PER_SCENE`` só gera aviso na interface."""
        skill = self._get(skill_id)
        with self._write_lock:
            current = [i for i in self._enabled() if i != skill.id]
            if enabled:
                if len(current) >= MAX_ENABLED:
                    raise SkillError("Skills ativas demais.", "limite_skills")
                current.append(skill.id)
            self.settings.update(skills_enabled=current)
        active = len(current)
        return {"id": skill.id, "enabled": enabled, "active": active, "max_active": MAX_ACTIVE_PER_SCENE,
                "over_limit": active > MAX_ACTIVE_PER_SCENE}

    def remove(self, skill_id: str) -> dict:
        """Remove uma skill **importada** (a pasta e o registro de origem). As do sistema só se desativam."""
        match = _ID.match(skill_id or "")
        if match and match.group(1) == SOURCE_SYSTEM:
            raise SkillError("As skills do sistema não podem ser removidas, só desativadas.", "skill_do_sistema")
        skill = self._get(skill_id)
        root = self.imported_dir
        if not inside(skill.path, root):
            raise SkillError("A pasta da skill está fora da pasta de skills.", "fora_das_pastas")
        with self._write_lock:
            shutil.rmtree(skill.path)
            with contextlib.suppress(FileNotFoundError):
                self._sidecar(skill.folder).unlink()
            self.settings.update(skills_enabled=[i for i in self._enabled() if i != skill.id])
        return {"removed": skill.id}

    def _install(self, name: str, files: dict[str, bytes], origin: dict) -> dict:
        """Grava ``files`` numa pasta temporária e a renomeia para ``<dados>/skills/<name>``."""
        root = self.imported_dir
        root.mkdir(parents=True, exist_ok=True)
        dest = root / name
        with self._write_lock:
            if dest.exists() or self._sidecar(name).exists():
                raise SkillError(
                    f"Já existe uma skill importada chamada {name}. Remova-a antes de importar de novo.", "skill_existente"
                )
            tmp = root / f".tmp-{secrets.token_hex(6)}"
            tmp.mkdir()
            try:
                for rel, data in files.items():
                    target = tmp.joinpath(*rel.split("/"))
                    if not inside(target, tmp):
                        raise SkillError("Caminho de arquivo inválido na skill.", "skill_invalida")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
                os.replace(tmp, dest)
            except BaseException:
                shutil.rmtree(tmp, ignore_errors=True)
                raise
            self._sidecar(name).write_text(json.dumps(origin, ensure_ascii=False, indent=2), encoding="utf-8")
            # A skill importada entra desativada (decisão de 2026-11-24).
            self.settings.update(skills_enabled=[i for i in self._enabled() if i != f"{SOURCE_IMPORTED}/{name}"])
        return self.detail(f"{SOURCE_IMPORTED}/{name}")

    @staticmethod
    def _require_trust(trusted: bool) -> None:
        if trusted is not True:
            raise SkillError("Marque \"Li o conteúdo e confio nesta fonte\" para importar.", "confirmacao_necessaria")

    @staticmethod
    def _check_sha(expected: str, data: bytes) -> None:
        if not _HEX64.match(expected or "") or _sha256_text(data) != expected:
            raise SkillError(
                "O SKILL.md mudou desde a prévia. Confira o conteúdo de novo antes de importar.", "conteudo_mudou"
            )

    # ---- GitHub
    async def _tree(self, owner: str, repo: str, commit: str) -> tuple[dict[str, dict], bool]:
        data = await self.client.get_json(f"/repos/{owner}/{repo}/git/trees/{commit}?recursive=1")
        if not isinstance(data, dict) or not isinstance(data.get("tree"), list):
            raise SkillError("O GitHub devolveu uma árvore de arquivos inválida.", "resposta_invalida")
        files: dict[str, dict] = {}
        for entry in data["tree"][:MAX_TREE_ENTRIES]:
            if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                continue
            mode, kind = str(entry.get("mode") or ""), entry.get("type")
            if kind != "blob":
                continue
            size = entry.get("size")
            files[entry["path"]] = {
                "size": size if isinstance(size, int) and size >= 0 else 0,
                "executable": mode == "100755",
                "link": mode == "120000",
            }
        return files, bool(data.get("truncated")) or len(data["tree"]) > MAX_TREE_ENTRIES

    async def _repo_info(self, owner: str, repo: str) -> dict:
        data = await self.client.get_json(f"/repos/{owner}/{repo}")
        if not isinstance(data, dict):
            raise SkillError("O GitHub devolveu uma resposta inválida.", "resposta_invalida")
        if data.get("private"):
            raise SkillError("Este repositório é privado; só repositórios públicos são aceitos.", "restrito")
        lic = data.get("license") if isinstance(data.get("license"), dict) else {}
        spdx = _text(lic.get("spdx_id"), 60)
        return {
            "default_branch": _text(data.get("default_branch"), 200) or "main",
            "license": spdx if spdx and spdx != "NOASSERTION" else (_text(lic.get("name"), 80) or None),
        }

    @staticmethod
    def _files_under(tree: dict[str, dict], folder: str) -> list[dict]:
        prefix = f"{folder}/" if folder else ""
        out = []
        for path, info in tree.items():
            if prefix and not path.startswith(prefix):
                continue
            rel = path[len(prefix):]
            if not rel or rel.split("/")[0] == ".git":
                continue
            status, reason = classify(rel, info["size"], executable=info["executable"], link=info["link"])
            out.append(_file_entry(rel, info["size"], status, reason))
        return apply_limits(out)

    async def _license_github(self, owner: str, repo: str, commit: str, folder: str, files: list[dict], meta: dict,
                              repo_license: str | None) -> tuple[str | None, str | None]:
        declared = _text(_meta_get(meta, "license"), 80)
        if declared:
            return declared, "skill"
        for item in files:
            if item["status"] == "texto" and _is_license_file(item["path"]):
                rel = f"{folder}/{item['path']}" if folder else item["path"]
                with contextlib.suppress(SkillError):
                    text = _decode_text((await self.client.get_raw(owner, repo, commit, rel, MAX_TEXT_FILE_BYTES))[:MAX_LICENSE_PEEK])
                    found = detect_license_text(text or "")
                    if found:
                        return found, "arquivo"
        if repo_license:
            return repo_license, "repositorio"
        return None, None

    async def _github_candidate(self, owner: str, repo: str, commit: str, folder: str, tree: dict[str, dict],
                                repo_license: str | None) -> dict:
        md_rel = f"{folder}/SKILL.md" if folder else "SKILL.md"
        raw = await self.client.get_raw(owner, repo, commit, md_rel, MAX_SKILL_MD_BYTES)
        text = _decode_text(raw)
        if text is None:
            raise SkillError("O SKILL.md não é um texto UTF-8.", "skill_invalida")
        meta, _ = parse_skill_md(text)
        files = self._files_under(tree, folder)
        base = posixpath.basename(folder) if folder else repo
        name = _text(meta.get("name"), 120) or base
        description = _text(meta.get("description"), DESCRIPTION_MAX)
        license_, license_source = await self._license_github(owner, repo, commit, folder, files, meta, repo_license)
        return {
            "path": folder, "folder": _dest_name(base), "name": name, "description": description,
            "license": license_, "license_source": license_source, "adult": is_adult(meta, name, _text(meta.get("description"), 5000)),
            "skill_md": text, "skill_md_sha256": _sha256_text(raw), "files": files,
            "text_bytes": sum(f["size"] for f in files if f["status"] == "texto"),
            "exists": (self.imported_dir / _dest_name(base)).exists(),
        }

    async def preview_github(self, text: str) -> dict:
        """Lê o texto colado, encontra as skills do repositório e devolve o conteúdo para conferência."""
        ref = parse_source(text)
        info = await self._repo_info(ref.owner, ref.repo)
        ref_name = ref.ref or info["default_branch"]
        commit_data = await self.client.get_json(f"/repos/{ref.owner}/{ref.repo}/commits/{quote(ref_name, safe='/')}")
        commit = _text(commit_data.get("sha") if isinstance(commit_data, dict) else None, 40).lower()
        if not _HEX40.match(commit):
            raise SkillError("O GitHub não informou o commit desta versão.", "resposta_invalida")
        tree, truncated = await self._tree(ref.owner, ref.repo, commit)
        md_dirs = {posixpath.dirname(p) for p, info_ in tree.items() if posixpath.basename(p) == "SKILL.md" and not info_["link"]}
        candidates = discover_skill_dirs(md_dirs, ref.path)
        if not candidates:
            where = f"em {ref.path}" if ref.path else "no raiz nem em skills/"
            raise SkillError(f"Nenhuma skill (SKILL.md) foi encontrada {where} deste repositório.", "sem_skill")

        wanted = [s.lower() for s in ref.skills]
        chosen = candidates
        if wanted:
            chosen = [c for c in candidates if posixpath.basename(c or ref.repo).lower() in wanted]
        found: list[dict] = []
        spent = 0
        more = 0
        pool = chosen if chosen or not wanted else candidates
        for folder in pool:
            if len(found) >= MAX_FOUND or spent >= MAX_PREVIEW_BYTES:
                more += 1
                continue
            md_rel = f"{folder}/SKILL.md" if folder else "SKILL.md"
            if tree.get(md_rel, {}).get("size", 0) > MAX_SKILL_MD_BYTES:
                continue
            try:
                item = await self._github_candidate(ref.owner, ref.repo, commit, folder, tree, info["license"])
            except SkillError as exc:
                if exc.code in ("limite_requisicoes", "rede"):
                    raise
                continue
            spent += len(item["skill_md"].encode("utf-8"))
            found.append(item)
        if wanted:
            found = [f for f in found if f["name"].lower() in wanted or posixpath.basename(f["path"] or ref.repo).lower() in wanted]
            if not found:
                names = ", ".join(ref.skills)
                raise SkillError(f"A skill {names} não foi encontrada neste repositório.", "sem_skill")
        missing = [s for s in ref.skills if s.lower() not in {f["name"].lower() for f in found}
                   and s.lower() not in {posixpath.basename(f["path"] or ref.repo).lower() for f in found}]
        return {
            "source": {
                "kind": "github", **ref.to_dict(), "ref": ref_name, "commit": commit,
                "url": f"https://github.com/{ref.owner}/{ref.repo}", "license": info["license"],
            },
            "skills": found,
            "more": more,
            "truncated": truncated,
            "missing": missing,
            "warning": NARRATION_WARNING,
            "limits": self.limits(),
        }

    async def import_github(self, owner: str, repo: str, commit: str, path: str, skill_md_sha256: str,
                            trusted: bool) -> dict:
        """Baixa só os arquivos de texto da pasta da skill, no commit conferido na prévia. Entra desativada."""
        self._require_trust(trusted)
        owner, repo = _check_repo(owner, repo)
        commit = (commit or "").lower()
        if not _HEX40.match(commit):
            raise SkillError("Commit inválido.", "comando_invalido")
        folder = _clean_path(path)
        async with self._import_lock:
            info = await self._repo_info(owner, repo)
            tree, _ = await self._tree(owner, repo, commit)
            md_rel = f"{folder}/SKILL.md" if folder else "SKILL.md"
            if md_rel not in tree or tree[md_rel]["link"]:
                raise SkillError("O SKILL.md não está mais neste caminho.", "sem_skill")
            raw = await self.client.get_raw(owner, repo, commit, md_rel, MAX_SKILL_MD_BYTES)
            self._check_sha(skill_md_sha256, raw)
            text = _decode_text(raw)
            if text is None:
                raise SkillError("O SKILL.md não é um texto UTF-8.", "skill_invalida")
            files = self._files_under(tree, folder)
            payload: dict[str, bytes] = {"SKILL.md": raw}
            ignored: list[dict] = []
            for item in files:
                if item["path"] == "SKILL.md":
                    continue
                if item["status"] != "texto":
                    ignored.append(item)
                    continue
                rel = f"{folder}/{item['path']}" if folder else item["path"]
                try:
                    data = await self.client.get_raw(owner, repo, commit, rel, MAX_TEXT_FILE_BYTES)
                except SkillError as exc:
                    if exc.code != "grande_demais":
                        raise
                    ignored.append({**item, "status": "ignorado", "reason": REASON_TEXT["grande"]})
                    continue
                if _decode_text(data) is None:
                    ignored.append({**item, "status": "ignorado", "reason": REASON_TEXT["tipo"]})
                    continue
                payload[item["path"]] = data
            meta, _ = parse_skill_md(text)
            base = posixpath.basename(folder) if folder else repo
            origin = {
                "kind": "github", "owner": owner, "repo": repo, "commit": commit, "path": folder,
                "url": f"https://github.com/{owner}/{repo}/tree/{commit}/{folder}".rstrip("/"),
                "repo_license": info["license"], "imported_at": _now(), "skill_md_sha256": skill_md_sha256,
                "name": _text(meta.get("name"), 120) or base, "ignored": ignored,
            }
            return await asyncio.to_thread(self._install, _dest_name(base), payload, origin)

    # ---- pasta local
    @staticmethod
    def _local_root(raw: str) -> Path:
        text = str(raw or "").strip().strip('"').strip()
        if not text or "\x00" in text or len(text) > 1024:
            raise SkillError("Informe o caminho completo de uma pasta.", "pasta_invalida")
        path = Path(text).expanduser()
        if not path.is_absolute():
            raise SkillError("Informe o caminho completo da pasta (por exemplo, D:\\Skills).", "pasta_invalida")
        if not path.exists():
            raise SkillError(f"A pasta não existe: {text}", "pasta_inexistente")
        if not path.is_dir():
            raise SkillError("O caminho informado não é uma pasta.", "pasta_invalida")
        resolved = path.resolve()
        if resolved.parent == resolved or resolved == Path.home().resolve():
            raise SkillError("Escolha a pasta da skill, não uma unidade inteira nem a pasta do usuário.", "pasta_invalida")
        return resolved

    def _local_dirs(self, root: Path) -> list[str]:
        if (root / "SKILL.md").is_file():
            return [""]
        md_dirs: set[str] = set()
        stack: list[tuple[Path, int]] = [(root, 0)]
        visited = 0
        while stack:
            folder, depth = stack.pop()
            visited += 1
            if visited > MAX_WALK_ENTRIES:
                break
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            for entry in entries:
                try:
                    if entry.is_symlink() or Path(entry.path).is_junction():
                        continue
                    if not entry.is_dir(follow_symlinks=False) or entry.name.startswith(".") or entry.name == "node_modules":
                        continue
                except OSError:
                    continue
                sub = Path(entry.path)
                rel = sub.relative_to(root).as_posix()
                if (sub / "SKILL.md").is_file() and not (sub / "SKILL.md").is_symlink():
                    md_dirs.add(rel)
                    continue  # o SKILL.md mais raso esconde os de dentro
                if depth + 1 < DISCOVERY_DEPTH:
                    stack.append((sub, depth + 1))
        return sorted(md_dirs)

    def _local_files(self, folder: Path) -> list[dict]:
        files, _ = _walk(folder)
        out = []
        for rel, size, link in files:
            status, reason = classify(rel, size, link=link)
            out.append(_file_entry(rel, size, status, reason))
        return apply_limits(out)

    def _local_candidate(self, root: Path, rel: str) -> dict | None:
        folder = root.joinpath(*rel.split("/")) if rel else root
        md = folder / "SKILL.md"
        try:
            if md.stat().st_size > MAX_SKILL_MD_BYTES:
                return None
            raw = md.read_bytes()
        except OSError:
            return None
        text = _decode_text(raw)
        if text is None:
            return None
        meta, _ = parse_skill_md(text)
        base = folder.name
        name = _text(meta.get("name"), 120) or base
        description = _text(meta.get("description"), DESCRIPTION_MAX)
        license_, license_source = _license_of_local(folder, meta)
        files = self._local_files(folder)
        return {
            "path": rel, "folder": _dest_name(base), "name": name, "description": description,
            "license": license_, "license_source": license_source, "adult": is_adult(meta, name, _text(meta.get("description"), 5000)),
            "skill_md": text, "skill_md_sha256": _sha256_text(raw), "files": files,
            "text_bytes": sum(f["size"] for f in files if f["status"] == "texto"),
            "exists": (self.imported_dir / _dest_name(base)).exists(),
        }

    def preview_folder(self, raw_path: str) -> dict:
        """Procura ``SKILL.md`` na pasta (ou em subpastas, até 3 níveis) e devolve o conteúdo para conferência."""
        root = self._local_root(raw_path)
        dirs = self._local_dirs(root)
        if not dirs:
            raise SkillError("Nenhuma skill (SKILL.md) foi encontrada nesta pasta.", "sem_skill")
        found: list[dict] = []
        more = 0
        for rel in dirs:
            if len(found) >= MAX_FOUND:
                more += 1
                continue
            item = self._local_candidate(root, rel)
            if item is not None:
                found.append(item)
        if not found:
            raise SkillError("As skills desta pasta são grandes demais ou não são texto.", "sem_skill")
        return {"source": {"kind": "pasta", "path": str(root)}, "skills": found, "more": more,
                "truncated": False, "missing": [], "warning": None, "limits": self.limits()}

    def import_folder(self, raw_path: str, rel: str, skill_md_sha256: str, trusted: bool) -> dict:
        """Copia só os arquivos de texto da pasta da skill. Nada na pasta de origem é alterado. Entra desativada."""
        self._require_trust(trusted)
        root = self._local_root(raw_path)
        rel = _clean_path(rel)
        folder = root.joinpath(*rel.split("/")) if rel else root
        if rel and not inside(folder, root):
            raise SkillError("A pasta da skill está fora da pasta escolhida.", "pasta_invalida")
        md = folder / "SKILL.md"
        try:
            if md.is_symlink() or md.stat().st_size > MAX_SKILL_MD_BYTES:
                raise SkillError("O SKILL.md é grande demais.", "grande_demais")
            raw = md.read_bytes()
        except OSError as exc:
            raise SkillError("O SKILL.md não foi encontrado nesta pasta.", "sem_skill") from exc
        self._check_sha(skill_md_sha256, raw)
        text = _decode_text(raw)
        if text is None:
            raise SkillError("O SKILL.md não é um texto UTF-8.", "skill_invalida")
        payload: dict[str, bytes] = {"SKILL.md": raw}
        ignored: list[dict] = []
        for item in self._local_files(folder):
            if item["path"] == "SKILL.md":
                continue
            if item["status"] != "texto":
                ignored.append(item)
                continue
            path = folder.joinpath(*item["path"].split("/"))
            try:
                if not inside(path, folder):
                    raise OSError("fora da pasta")
                data = path.read_bytes()
            except OSError:
                ignored.append({**item, "status": "ignorado", "reason": REASON_TEXT["link"]})
                continue
            if len(data) > MAX_TEXT_FILE_BYTES or _decode_text(data) is None:
                ignored.append({**item, "status": "ignorado", "reason": REASON_TEXT["tipo"]})
                continue
            payload[item["path"]] = data
        meta, _ = parse_skill_md(text)
        origin = {
            "kind": "pasta", "path": str(folder), "imported_at": _now(), "skill_md_sha256": skill_md_sha256,
            "name": _text(meta.get("name"), 120) or folder.name, "ignored": ignored,
        }
        return self._install(_dest_name(folder.name), payload, origin)

    @staticmethod
    def limits() -> dict:
        return {
            "skill_md_bytes": MAX_SKILL_MD_BYTES, "file_bytes": MAX_TEXT_FILE_BYTES, "skill_bytes": MAX_SKILL_BYTES,
            "skill_files": MAX_SKILL_FILES, "found": MAX_FOUND,
        }


__all__ = [
    "GitHubClient", "MAX_ACTIVE_PER_SCENE", "NARRATION_WARNING", "SOURCE_IMPORTED", "SOURCE_SYSTEM", "Skill",
    "SkillError", "SkillManager", "SourceRef", "apply_limits", "classify", "detect_license_text",
    "discover_skill_dirs", "is_adult", "parse_skill_md", "parse_source",
]
