"""Rotas ``/skills``: lista, detalhes, ativar, remover e importação em dois passos (sem rede)."""

from __future__ import annotations

import shutil

import httpx
import pytest

from henduran.ai import skills as sk
from henduran.ai.skills import GitHubClient, SkillManager
from henduran.paths import DataPaths
from henduran.providers.fake import FakeNarratorProvider

from .conftest import RunningServer, open_settings, run_server
from .fake_github import COMMIT, SKILL_TAVERNS, FakeGitHub

SYSTEM_SAMPLE = ("agentic", "bdsm", "defold-core", "abstraction-concrete-examples")


@pytest.fixture
def setup(tmp_path):
    paths = DataPaths(tmp_path / "dados").ensure()
    system = tmp_path / "acervo"
    for name in SYSTEM_SAMPLE:  # amostra do acervo real, para o teste ser rápido
        shutil.copytree(sk.SYSTEM_SKILLS_DIR / name, system / name)
    fake = FakeGitHub()
    mgr = SkillManager(paths, open_settings(paths), system_dir=system, client=GitHubClient(fake.transport()))
    with run_server(FakeNarratorProvider(delay=0), skills=mgr) as srv:
        yield srv, mgr, fake, tmp_path


def call(srv: RunningServer, method: str, path: str, **kw) -> httpx.Response:
    return httpx.request(method, f"{srv.base_url}{path}", headers=srv.auth, timeout=30, **kw)


ROUTES = [
    ("GET", "/skills"), ("GET", "/skills/sistema/agentic"), ("POST", "/skills/sistema/agentic/enabled"),
    ("DELETE", "/skills/importada/x"), ("POST", "/skills/import/github/preview"), ("POST", "/skills/import/github"),
    ("POST", "/skills/import/folder/preview"), ("POST", "/skills/import/folder"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_routes_require_token(setup, method, path):
    srv = setup[0]
    assert httpx.request(method, f"{srv.base_url}{path}", timeout=10).status_code == 401


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_routes_without_manager_are_503(fast_server, method, path):
    resp = call(fast_server, method, path, json={})
    assert resp.status_code in (503, 422)
    if resp.status_code == 503:
        assert resp.json()["detail"]["code"] == "skills_unavailable"


def test_list_detail_enable_and_system_not_removable(setup):
    srv, *_ = setup
    out = call(srv, "GET", "/skills").json()
    assert out["counts"] == {"total": 4, "active": 0, "system": 4, "imported": 0, "adult": 1}
    assert out["max_active"] == 3
    detail = call(srv, "GET", "/skills/sistema/defold-core").json()
    assert any(f["reason"] == "ignorado: nunca é executado" for f in detail["files"])
    assert call(srv, "GET", "/skills/outra/agentic").status_code == 404
    assert call(srv, "GET", "/skills/sistema/nao-existe").json()["detail"]["code"] == "skill_nao_encontrada"
    for name in SYSTEM_SAMPLE:
        resp = call(srv, "POST", f"/skills/sistema/{name}/enabled", json={"enabled": True})
        assert resp.status_code == 200
    assert resp.json()["over_limit"] is True and resp.json()["active"] == 4
    resp = call(srv, "DELETE", "/skills/sistema/agentic")
    assert resp.status_code == 403 and resp.json()["detail"]["code"] == "skill_do_sistema"


def test_github_import_flow(setup):
    srv, mgr, fake, _ = setup
    preview = call(srv, "POST", "/skills/import/github/preview",
                   json={"text": "npx skills add https://github.com/dono/rpg-skills --skill taverns"})
    assert preview.status_code == 200
    item = preview.json()["skills"][0]
    assert item["skill_md"] == SKILL_TAVERNS
    body = {"owner": "dono", "repo": "rpg-skills", "commit": COMMIT, "path": item["path"],
            "skill_md_sha256": item["skill_md_sha256"]}
    resp = call(srv, "POST", "/skills/import/github", json=body)
    assert resp.status_code == 400 and resp.json()["detail"]["code"] == "confirmacao_necessaria"
    resp = call(srv, "POST", "/skills/import/github", json={**body, "trusted": True})
    assert resp.status_code == 201
    assert resp.json()["enabled"] is False
    listed = call(srv, "GET", "/skills").json()
    assert listed["counts"]["imported"] == 1 and listed["counts"]["active"] == 0
    assert "skills/taverns/scripts/gerar.py" not in fake.raw_requests
    assert call(srv, "DELETE", "/skills/importada/taverns").json() == {"removed": "importada/taverns"}
    bad = call(srv, "POST", "/skills/import/github/preview", json={"text": "npx skills add https://gitlab.com/a/b"})
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "comando_invalido"


def test_folder_import_flow(setup):
    srv, mgr, _, tmp_path = setup
    folder = tmp_path / "origem" / "tavernas"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(SKILL_TAVERNS, encoding="utf-8", newline="\n")
    (folder / "gerar.py").write_text("print('nunca')\n", encoding="utf-8")
    preview = call(srv, "POST", "/skills/import/folder/preview", json={"path": str(folder)})
    assert preview.status_code == 200
    item = preview.json()["skills"][0]
    assert {f["path"]: f["status"] for f in item["files"]} == {"SKILL.md": "texto", "gerar.py": "ignorado"}
    resp = call(srv, "POST", "/skills/import/folder", json={
        "path": str(folder), "folder": item["path"], "skill_md_sha256": item["skill_md_sha256"], "trusted": True,
    })
    assert resp.status_code == 201 and resp.json()["id"] == "importada/tavernas"
    assert not (mgr.imported_dir / "tavernas" / "gerar.py").exists()
    again = call(srv, "POST", "/skills/import/folder", json={
        "path": str(folder), "folder": "", "skill_md_sha256": item["skill_md_sha256"], "trusted": True,
    })
    assert again.status_code == 409 and again.json()["detail"]["code"] == "skill_existente"
    missing = call(srv, "POST", "/skills/import/folder/preview", json={"path": str(tmp_path / "nada")})
    assert missing.status_code == 404
