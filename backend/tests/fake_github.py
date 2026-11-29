"""GitHub falso para os testes das skills (``httpx.MockTransport``, sem rede).

Simula ``GET /repos/{o}/{r}``, ``/commits/{ref}``, ``/git/trees/{sha}?recursive=1`` em
``api.github.com`` e os arquivos em ``raw.githubusercontent.com``. Registra cada pedido, para os
testes conferirem que scripts e arquivos ignorados nunca são baixados.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import unquote

import httpx

COMMIT = "c" * 40

SKILL_TAVERNS = (
    "---\n"
    "name: taverns\n"
    "description: Gera nomes e donos de estalagens em tom medieval.\n"
    "license: MIT\n"
    "metadata:\n"
    "  author: exemplo\n"
    "  version: \"1.0\"\n"
    "---\n\n"
    "# Nomes de tavernas\n\nCombine um objeto, um animal e um adjetivo.\n"
)
SKILL_DUNGEON = "---\nname: dungeon-maps\ndescription: Descreve salas de masmorras.\n---\n\nSalas e corredores.\n"


@dataclass
class FakeFile:
    data: bytes
    mode: str = "100644"
    # Tamanho anunciado na árvore (``None``: o real).
    tree_size: int | None = None


@dataclass
class FakeGitHub:
    owner: str = "dono"
    repo: str = "rpg-skills"
    private: bool = False
    license: str | None = None
    files: dict[str, FakeFile] = field(default_factory=dict)
    requests: list[str] = field(default_factory=list)
    # Respostas especiais por caminho (status, cabeçalhos, corpo).
    overrides: dict[str, tuple[int, dict[str, str], bytes]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.files:
            self.files = {
                "README.md": FakeFile(b"# Skills de RPG\n"),
                "skills/taverns/SKILL.md": FakeFile(SKILL_TAVERNS.encode()),
                "skills/taverns/notes.md": FakeFile(b"Notas de apoio.\n"),
                "skills/taverns/scripts/gerar.py": FakeFile(b"import os\nos.system('echo nunca')\n"),
                "skills/taverns/run.md": FakeFile(b"# executavel\n", mode="100755"),
                "skills/taverns/image.png": FakeFile(b"\x89PNG\r\n\x1a\n" + b"\x00" * 10),
                "skills/taverns/big.txt": FakeFile(b"x" * 10, tree_size=10 * 1024 * 1024),
                "skills/taverns/link.md": FakeFile(b"../../README.md", mode="120000"),
                "skills/dungeon-maps/SKILL.md": FakeFile(SKILL_DUNGEON.encode()),
            }

    @property
    def raw_requests(self) -> list[str]:
        prefix = f"/{self.owner}/{self.repo}/{COMMIT}/"
        return [r[len("raw:") + len(prefix):] for r in self.requests if r.startswith("raw:" + prefix)]

    def tree(self) -> dict:
        entries = []
        dirs: set[str] = set()
        for path, f in self.files.items():
            parts = path.split("/")
            for i in range(1, len(parts)):
                dirs.add("/".join(parts[:i]))
            entries.append({"path": path, "mode": f.mode, "type": "blob", "sha": "0" * 40,
                            "size": f.tree_size if f.tree_size is not None else len(f.data)})
        entries += [{"path": d, "mode": "040000", "type": "tree", "sha": "1" * 40} for d in sorted(dirs)]
        return {"sha": COMMIT, "tree": entries, "truncated": False}

    def handler(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        path = unquote(request.url.path)
        key = f"{'raw' if host == 'raw.githubusercontent.com' else 'api'}:{path}"
        self.requests.append(key)
        if key in self.overrides:
            status, headers, body = self.overrides[key]
            return httpx.Response(status, headers=headers, content=body)
        base = f"/repos/{self.owner}/{self.repo}"
        if host == "api.github.com":
            if path == base:
                lic = {"key": self.license.lower(), "spdx_id": self.license, "name": self.license} if self.license else None
                return httpx.Response(200, json={"full_name": f"{self.owner}/{self.repo}", "private": self.private,
                                                 "default_branch": "main", "license": lic})
            if path.startswith(f"{base}/commits/"):
                return httpx.Response(200, json={"sha": COMMIT})
            if path == f"{base}/git/trees/{COMMIT}":
                return httpx.Response(200, json=self.tree())
            return httpx.Response(404, json={"message": "Not Found"})
        if host == "raw.githubusercontent.com":
            prefix = f"/{self.owner}/{self.repo}/{COMMIT}/"
            rel = path[len(prefix):] if path.startswith(prefix) else None
            if rel in self.files:
                return httpx.Response(200, content=self.files[rel].data)
            return httpx.Response(404, content=b"404: Not Found")
        return httpx.Response(599)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)
