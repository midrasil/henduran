"""Skills: comando colado, descoberta, arquivos ignorados, acervo do sistema, importação (sem rede)."""

from __future__ import annotations

import builtins
import hashlib
import json
import pathlib
from pathlib import Path

import httpx
import pytest

from henduran.ai import skills as sk
from henduran.ai.skills import GitHubClient, SkillError, SkillManager, parse_source
from henduran.paths import DataPaths

from .conftest import open_settings
from .fake_github import COMMIT, SKILL_TAVERNS, FakeFile, FakeGitHub


# ------------------------------------------------------------------ comando colado
@pytest.mark.parametrize(
    ("text", "owner", "repo", "ref", "path", "skills"),
    [
        ("npx skills add https://github.com/dono/repo --skill nome", "dono", "repo", None, "", ["nome"]),
        ("npx skills add vercel-labs/agent-skills --skill frontend-design --skill skill-creator",
         "vercel-labs", "agent-skills", None, "", ["frontend-design", "skill-creator"]),
        ("npx skills add vercel-labs/agent-skills -s frontend-design skill-creator -g -y",
         "vercel-labs", "agent-skills", None, "", ["frontend-design", "skill-creator"]),
        ('npx skills add owner/repo --skill "Convex Best Practices"', "owner", "repo", None, "", ["Convex Best Practices"]),
        ("npx -y skills@latest add owner/repo -a claude-code --copy", "owner", "repo", None, "", []),
        ("npx skills add owner/repo --skill '*' -a claude-code", "owner", "repo", None, "", []),
        ("npx skills add owner/repo --all", "owner", "repo", None, "", []),
        ("$ npx skills add owner/repo --skill=um", "owner", "repo", None, "", ["um"]),
        ("dono/repo", "dono", "repo", None, "", []),
        ("dono/repo@minha-skill", "dono", "repo", None, "", ["minha-skill"]),
        ("npx skills add owner/repo@v1.2.3 --skill my-skill", "owner", "repo", "v1.2.3", "", ["my-skill"]),
        ("https://github.com/dono/repo", "dono", "repo", None, "", []),
        ("github.com/dono/repo.git", "dono", "repo", None, "", []),
        ("https://github.com/vercel-labs/agent-skills/tree/main/skills/web-design-guidelines",
         "vercel-labs", "agent-skills", "main", "skills/web-design-guidelines", []),
        ("https://github.com/dono/repo/blob/main/skills/x/SKILL.md", "dono", "repo", "main", "skills/x", []),
        ("git@github.com:vercel-labs/agent-skills.git", "vercel-labs", "agent-skills", None, "", []),
        ("https://skills.sh/dono/repo/nome-da-skill", "dono", "repo", None, "", ["nome-da-skill"]),
        ("  npx   skills   add   dono/repo   ", "dono", "repo", None, "", []),
    ],
)
def test_parse_source_accepts(text, owner, repo, ref, path, skills):
    out = parse_source(text)
    assert (out.owner, out.repo, out.ref, out.path, out.skills) == (owner, repo, ref, path, skills)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "npx other-tool add dono/repo",
        "npx skills remove dono/repo",
        "npx skills add https://gitlab.com/org/repo",
        "npx skills add ./my-local-skills",
        "npx skills add C:\\skills",
        "https://example.com/download/my-skill",
        "dono/repo/extra",
        "npx skills add 'dono/repo",
        "npx skills add --skill x",
        "https://github.com/dono/repo/tree/main/../segredo",
        "dono_com_sublinhado!/repo",
        "x" * 3000,
        "npx skills add dono/repo --skill",
    ],
)
def test_parse_source_rejects(text):
    with pytest.raises(SkillError) as err:
        parse_source(text)
    assert err.value.code in ("comando_invalido", "repo_invalido")


# ------------------------------------------------------------------ frontmatter e etiquetas
def test_parse_skill_md_subset_of_yaml():
    text = (
        "\ufeff---\r\nname: \"Nome: com dois pontos\"\r\ndescription: >\r\n  Linha um\r\n  linha dois\r\n"
        "license: 'MIT'\r\nmetadata:\r\n  author: alguém\r\n  version: \"0.1.0\"\r\ntags:\r\n  - noir\r\n  - taverna\r\n"
        "inputs:\r\n  - name: KEY\r\n    required: true\r\n---\r\n\r\n# Corpo\r\n"
    )
    meta, body = sk.parse_skill_md(text)
    assert meta["name"] == "Nome: com dois pontos"
    assert meta["description"] == "Linha um linha dois"
    assert meta["license"] == "MIT"
    assert meta["metadata"] == {"author": "alguém", "version": "0.1.0"}
    assert meta["tags"] == ["noir", "taverna"]
    assert body == "# Corpo"
    assert sk.parse_skill_md("sem frontmatter") == ({}, "sem frontmatter")


def test_adult_tag_from_metadata_or_words():
    assert sk.is_adult({"nsfw": True}, "x", "")
    assert sk.is_adult({"metadata": {"rating": "explicit"}}, "x", "")
    assert sk.is_adult({}, "foreplay", "Use when writing smut/RP stories.")
    assert sk.is_adult({"tags": ["NSFW"]}, "x", "")
    assert not sk.is_adult({}, "tavernas", "Nomes de estalagens; explicitly medieval, Essex.")


# ------------------------------------------------------------------ arquivos
@pytest.mark.parametrize(
    ("rel", "kw", "expected"),
    [
        ("SKILL.md", {}, ("texto", None)),
        ("references/a.md", {}, ("texto", None)),
        ("LICENSE", {}, ("texto", None)),
        ("data/x.json", {}, ("texto", None)),
        ("scripts/run.py", {}, ("ignorado", "script")),
        ("tools/x.sh", {}, ("ignorado", "script")),
        ("bin/app.exe", {}, ("ignorado", "script")),
        ("x.ps1", {}, ("ignorado", "script")),
        ("notes.md", {"executable": True}, ("ignorado", "script")),
        ("img.png", {}, ("ignorado", "tipo")),
        ("link.md", {"link": True}, ("ignorado", "link")),
    ],
)
def test_classify(rel, kw, expected):
    assert sk.classify(rel, 10, **kw) == expected


def test_classify_size_caps():
    assert sk.classify("SKILL.md", sk.MAX_SKILL_MD_BYTES + 1) == ("ignorado", "grande")
    assert sk.classify("a.md", sk.MAX_TEXT_FILE_BYTES + 1) == ("ignorado", "grande")
    assert sk.classify("a.md", sk.MAX_TEXT_FILE_BYTES + 1, limits=False) == ("texto", None)


def test_apply_limits_counts_and_bytes(monkeypatch):
    monkeypatch.setattr(sk, "MAX_SKILL_FILES", 3)
    files = [sk._file_entry(f"r/{i}.md", 10, "texto", None) for i in range(5)] + [sk._file_entry("SKILL.md", 10, "texto", None)]
    out = sk.apply_limits(files)
    assert out[0]["path"] == "SKILL.md"
    assert [f["status"] for f in out] == ["texto", "texto", "texto", "ignorado", "ignorado", "ignorado"]
    assert out[-1]["reason"] == sk.REASON_TEXT["limite"]


def test_discover_skill_dirs_root_and_skills_folder():
    dirs = {"", "skills/a", "skills/a/inner", "skills/cat/b", "skills/c/d/e", "skills/c/d/e/f/g", "examples/z", "skills"}
    assert sk.discover_skill_dirs(dirs) == ["", "skills/a", "skills/c/d/e", "skills/cat/b"]
    assert sk.discover_skill_dirs({"tools/x"}) == []
    assert sk.discover_skill_dirs(dirs, "skills/cat") == ["skills/cat/b"]
    assert sk.discover_skill_dirs(dirs, "skills/a") == ["skills/a"]


# ------------------------------------------------------------------ acervo do sistema
@pytest.fixture
def paths(tmp_path):
    return DataPaths(tmp_path / "dados").ensure()


def test_system_acervo_matches_manifest():
    manifest = json.loads((sk.SYSTEM_SKILLS_DIR.parent / "caliope.manifest.json").read_text(encoding="utf-8"))
    assert manifest["commit"] == sk.CALIOPE_COMMIT
    assert manifest["skills_count"] == 520
    folders = sorted(p.name for p in sk.SYSTEM_SKILLS_DIR.iterdir() if p.is_dir())
    assert folders == [s["folder"] for s in manifest["skills"]]
    for entry in manifest["skills"]:
        data = (sk.SYSTEM_SKILLS_DIR / entry["folder"] / "SKILL.md").read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["skill_md_sha256"], entry["folder"]


def test_system_list_all_disabled_by_default(paths):
    mgr = SkillManager(paths, open_settings(paths))
    out = mgr.list()
    assert out["counts"]["system"] == 520
    assert out["counts"]["imported"] == 0
    assert out["counts"]["active"] == 0
    assert out["max_active"] == 3
    by_id = {s["id"]: s for s in out["skills"]}
    assert by_id["sistema/agentic"]["license"] == "MIT"
    assert by_id["sistema/abstraction-concrete-examples"]["license"] is None
    assert by_id["sistema/bdsm"]["adult"] is True
    assert by_id["sistema/agentic"]["adult"] is False
    assert sum(1 for s in out["skills"] if s["license"]) == 81
    assert all(s["origin"]["kind"] == "caliope" for s in out["skills"])


def test_enable_more_than_three_is_allowed_with_flag(paths):
    mgr = SkillManager(paths, open_settings(paths))
    ids = ["sistema/agentic", "sistema/ant", "sistema/artistic", "sistema/basic"]
    results = [mgr.set_enabled(i, True) for i in ids]
    assert [r["over_limit"] for r in results] == [False, False, False, True]
    assert mgr.list()["counts"]["active"] == 4
    assert mgr.set_enabled("sistema/basic", False)["over_limit"] is False
    with pytest.raises(SkillError) as err:
        mgr.set_enabled("sistema/nao-existe", True)
    assert err.value.code == "skill_nao_encontrada"
    with pytest.raises(SkillError):
        mgr.set_enabled("sistema/../x", True)


def test_system_skill_cannot_be_removed(paths):
    mgr = SkillManager(paths, open_settings(paths))
    with pytest.raises(SkillError) as err:
        mgr.remove("sistema/agentic")
    assert err.value.code == "skill_do_sistema"


def test_detail_marks_scripts_and_never_opens_them(paths, monkeypatch):
    mgr = SkillManager(paths, open_settings(paths))
    mgr.list()  # carrega o acervo antes de vigiar as leituras
    opened: list[str] = []
    real_open, real_read_bytes, real_read_text = builtins.open, pathlib.Path.read_bytes, pathlib.Path.read_text

    def spy_open(file, *a, **kw):
        opened.append(str(file))
        return real_open(file, *a, **kw)

    def spy_read_bytes(self):
        opened.append(str(self))
        return real_read_bytes(self)

    def spy_read_text(self, *a, **kw):
        opened.append(str(self))
        return real_read_text(self, *a, **kw)

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(pathlib.Path, "read_bytes", spy_read_bytes)
    monkeypatch.setattr(pathlib.Path, "read_text", spy_read_text)
    out = mgr.detail("sistema/defold-core")
    monkeypatch.undo()
    files = {f["path"]: f for f in out["files"]}
    script = files["scripts/check_defold_project.py"]
    assert script["status"] == "ignorado" and script["reason"] == "ignorado: nunca é executado"
    assert files["SKILL.md"]["status"] == "texto"
    assert out["skill_md"].startswith("---")
    assert out["removable"] is False
    assert not [p for p in opened if p.lower().endswith(".py")]


# ------------------------------------------------------------------ GitHub
@pytest.fixture
def github(paths):
    fake = FakeGitHub()
    mgr = SkillManager(paths, open_settings(paths), system_dir=paths.root / "sem-acervo",
                       client=GitHubClient(fake.transport()))
    return mgr, fake


async def test_preview_lists_content_license_and_ignored_files(github):
    mgr, fake = github
    out = await mgr.preview_github("npx skills add https://github.com/dono/rpg-skills --skill taverns")
    assert out["source"]["commit"] == COMMIT and out["source"]["ref"] == "main"
    assert out["warning"] == sk.NARRATION_WARNING
    [item] = out["skills"]
    assert item["name"] == "taverns" and item["path"] == "skills/taverns"
    assert item["license"] == "MIT" and item["license_source"] == "skill"
    assert item["skill_md"] == SKILL_TAVERNS
    assert item["skill_md_sha256"] == hashlib.sha256(SKILL_TAVERNS.encode()).hexdigest()
    files = {f["path"]: (f["status"], f["reason"]) for f in item["files"]}
    assert files["notes.md"] == ("texto", None)
    assert files["scripts/gerar.py"] == ("ignorado", "ignorado: nunca é executado")
    assert files["run.md"] == ("ignorado", "ignorado: nunca é executado")
    assert files["image.png"][0] == "ignorado"
    assert files["big.txt"] == ("ignorado", "ignorado: grande demais")
    assert files["link.md"] == ("ignorado", "ignorado: atalho ou link")
    # Na prévia só o SKILL.md é baixado.
    assert fake.raw_requests == ["skills/taverns/SKILL.md"]


async def test_preview_without_filter_lists_all_and_warns_without_license(github):
    mgr, _ = github
    out = await mgr.preview_github("dono/rpg-skills")
    names = {s["name"]: s for s in out["skills"]}
    assert set(names) == {"taverns", "dungeon-maps"}
    assert names["dungeon-maps"]["license"] is None


async def test_preview_uses_repo_license_when_skill_has_none(paths):
    fake = FakeGitHub(license="Apache-2.0")
    mgr = SkillManager(paths, open_settings(paths), system_dir=paths.root / "x", client=GitHubClient(fake.transport()))
    out = await mgr.preview_github("dono/rpg-skills --skill dungeon-maps")
    assert out["skills"][0]["license"] == "Apache-2.0"
    assert out["skills"][0]["license_source"] == "repositorio"


async def test_import_requires_trust_and_same_content(github):
    mgr, _ = github
    preview = await mgr.preview_github("dono/rpg-skills --skill taverns")
    item = preview["skills"][0]
    with pytest.raises(SkillError) as err:
        await mgr.import_github("dono", "rpg-skills", COMMIT, item["path"], item["skill_md_sha256"], False)
    assert err.value.code == "confirmacao_necessaria"
    with pytest.raises(SkillError) as err:
        await mgr.import_github("dono", "rpg-skills", COMMIT, item["path"], "0" * 64, True)
    assert err.value.code == "conteudo_mudou"
    assert not (mgr.imported_dir / "taverns").exists()


async def test_import_github_text_only_and_disabled(github):
    mgr, fake = github
    preview = await mgr.preview_github("dono/rpg-skills --skill taverns")
    item = preview["skills"][0]
    fake.requests.clear()
    out = await mgr.import_github("dono", "rpg-skills", COMMIT, item["path"], item["skill_md_sha256"], True)
    assert out["id"] == "importada/taverns"
    assert out["enabled"] is False
    assert out["removable"] is True
    assert out["license"] == "MIT"
    assert out["origin"]["kind"] == "github" and out["origin"]["commit"] == COMMIT
    on_disk = sorted(p.relative_to(mgr.imported_dir / "taverns").as_posix()
                     for p in (mgr.imported_dir / "taverns").rglob("*") if p.is_file())
    assert on_disk == ["SKILL.md", "notes.md"]
    assert sorted(fake.raw_requests) == ["skills/taverns/SKILL.md", "skills/taverns/notes.md"]
    ignored = {f["path"]: f["reason"] for f in out["files"] if f["status"] == "ignorado"}
    assert ignored["scripts/gerar.py"] == "ignorado: nunca é executado"
    listed = {s["id"]: s for s in mgr.list()["skills"]}
    assert listed["importada/taverns"]["enabled"] is False
    assert mgr.list()["counts"]["active"] == 0
    with pytest.raises(SkillError) as err:
        await mgr.import_github("dono", "rpg-skills", COMMIT, item["path"], item["skill_md_sha256"], True)
    assert err.value.code == "skill_existente"
    mgr.set_enabled("importada/taverns", True)
    assert mgr.remove("importada/taverns") == {"removed": "importada/taverns"}
    assert not (mgr.imported_dir / "taverns").exists()
    assert not (mgr.imported_dir / "taverns.henduran.json").exists()
    assert mgr.list()["counts"]["active"] == 0


async def test_skill_md_over_limit_is_not_downloaded(paths):
    fake = FakeGitHub()
    fake.files = {"SKILL.md": FakeFile(b"x", tree_size=sk.MAX_SKILL_MD_BYTES + 1)}
    mgr = SkillManager(paths, open_settings(paths), system_dir=paths.root / "x", client=GitHubClient(fake.transport()))
    out = await mgr.preview_github("dono/rpg-skills")
    assert out["skills"] == []
    assert fake.raw_requests == []


async def test_raw_download_stops_at_limit_even_if_server_lies():
    fake = FakeGitHub()
    fake.files["SKILL.md"] = FakeFile(b"y" * 5000, tree_size=10)
    client = GitHubClient(fake.transport())
    with pytest.raises(SkillError) as err:
        await client.get_raw("dono", "rpg-skills", COMMIT, "SKILL.md", 1000)
    assert err.value.code == "grande_demais"
    fake.overrides[f"raw:/dono/rpg-skills/{COMMIT}/README.md"] = (200, {"content-length": "999999"}, b"")
    with pytest.raises(SkillError) as err:
        await client.get_raw("dono", "rpg-skills", COMMIT, "README.md", 1000)
    assert err.value.code == "grande_demais"


@pytest.mark.parametrize(
    ("status", "headers", "code"),
    [
        (302, {"location": "https://evil.example.com/x"}, "destino_inesperado"),
        (302, {"location": "http://api.github.com/repos/dono/rpg-skills"}, "destino_inesperado"),
        (403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1999999999"}, "limite_requisicoes"),
        (429, {}, "limite_requisicoes"),
        (404, {}, "nao_encontrado"),
        (500, {}, "rede"),
    ],
)
async def test_github_errors(github, status, headers, code):
    mgr, fake = github
    fake.overrides["api:/repos/dono/rpg-skills"] = (status, headers, b"{}")
    with pytest.raises(SkillError) as err:
        await mgr.preview_github("dono/rpg-skills")
    assert err.value.code == code


async def test_private_repo_and_no_skills(paths):
    fake = FakeGitHub(private=True)
    mgr = SkillManager(paths, open_settings(paths), system_dir=paths.root / "x", client=GitHubClient(fake.transport()))
    with pytest.raises(SkillError) as err:
        await mgr.preview_github("dono/rpg-skills")
    assert err.value.code == "restrito"
    fake.private = False
    fake.files = {"README.md": FakeFile(b"oi")}
    with pytest.raises(SkillError) as err:
        await mgr.preview_github("dono/rpg-skills")
    assert err.value.code == "sem_skill"
    with pytest.raises(SkillError) as err:
        await mgr.preview_github("dono/rpg-skills --skill nao-existe")
    assert err.value.code == "sem_skill"


async def test_transport_error_is_network_error(paths):
    def boom(_request):
        raise httpx.ConnectError("sem rede")

    mgr = SkillManager(paths, open_settings(paths), system_dir=paths.root / "x",
                       client=GitHubClient(httpx.MockTransport(boom)))
    with pytest.raises(SkillError) as err:
        await mgr.preview_github("dono/rpg-skills")
    assert err.value.code == "rede"


# ------------------------------------------------------------------ pasta local
def make_local_skill(root: Path) -> Path:
    folder = root / "minhas" / "tavernas"
    (folder / "scripts").mkdir(parents=True)
    (folder / "SKILL.md").write_text(SKILL_TAVERNS, encoding="utf-8", newline="\n")
    (folder / "notes.md").write_text("Notas.\n", encoding="utf-8")
    (folder / "scripts" / "run.ps1").write_text("Remove-Item -Recurse C:\\\n", encoding="utf-8")
    (folder / "tool.exe").write_bytes(b"MZ\x00\x00")
    return folder


def test_folder_preview_and_import_copies_text_only(paths, tmp_path):
    mgr = SkillManager(paths, open_settings(paths), system_dir=paths.root / "x")
    folder = make_local_skill(tmp_path / "origem")
    before = sorted(p.as_posix() for p in folder.rglob("*"))
    out = mgr.preview_folder(str(tmp_path / "origem"))
    [item] = out["skills"]
    assert item["path"] == "minhas/tavernas" and item["folder"] == "tavernas"
    files = {f["path"]: f["status"] for f in item["files"]}
    assert files == {"SKILL.md": "texto", "notes.md": "texto", "scripts/run.ps1": "ignorado", "tool.exe": "ignorado"}
    with pytest.raises(SkillError) as err:
        mgr.import_folder(str(tmp_path / "origem"), item["path"], item["skill_md_sha256"], False)
    assert err.value.code == "confirmacao_necessaria"
    done = mgr.import_folder(str(tmp_path / "origem"), item["path"], item["skill_md_sha256"], True)
    assert done["id"] == "importada/tavernas" and done["enabled"] is False
    assert done["origin"]["kind"] == "pasta"
    copied = sorted(p.name for p in (mgr.imported_dir / "tavernas").rglob("*") if p.is_file())
    assert copied == ["SKILL.md", "notes.md"]
    assert sorted(p.as_posix() for p in folder.rglob("*")) == before  # a origem não muda


def test_folder_errors(paths, tmp_path):
    mgr = SkillManager(paths, open_settings(paths), system_dir=paths.root / "x")
    for raw, code in [("relativa", "pasta_invalida"), (str(tmp_path / "nao-existe"), "pasta_inexistente"),
                      ("", "pasta_invalida")]:
        with pytest.raises(SkillError) as err:
            mgr.preview_folder(raw)
        assert err.value.code == code
    (tmp_path / "vazia").mkdir()
    with pytest.raises(SkillError) as err:
        mgr.preview_folder(str(tmp_path / "vazia"))
    assert err.value.code == "sem_skill"
    make_local_skill(tmp_path / "o")
    with pytest.raises(SkillError):
        mgr.import_folder(str(tmp_path / "o"), "../fora", "0" * 64, True)
