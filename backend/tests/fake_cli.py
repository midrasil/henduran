"""Imitação dos CLIs ``claude``, ``opencode`` e ``codex`` para os testes dos provedores por CLI (sem rede).

Uso: ``[sys.executable, fake_cli.py, ...argumentos do CLI]``. Comportamento pelo ambiente:

- ``FAKE_CLI_RECORD``: arquivo onde gravar argv, pasta atual (e o que havia nela), stdin, o texto
  do ``--system-prompt-file`` e as variáveis ``OPENCODE_*``/``HENDURAN_*`` recebidas.
- ``--version``: imprime ``FAKE_CLI_VERSION`` (padrão ``2.1.332 (Claude Code)``).
- ``auth status --json``: imprime ``FAKE_CLI_AUTH`` (padrão ``{"loggedIn": true}``).
- ``models``: imprime ``FAKE_CLI_MODELS`` (padrão: dois modelos ``provedor/modelo``, uma linha cada).
- Codex: ``login status`` escreve ``FAKE_CLI_LOGIN`` na stderr (padrão ``Logged in using ChatGPT``;
  sai com 1 se tiver "Not logged in"); ``debug models`` imprime o arquivo ``FAKE_CLI_CODEX_MODELS``
  (padrão ``fixtures/cli/codex_models.json``); ``debug prompt-input`` grava o argv e o
  ``CODEX_HOME`` em ``FAKE_CLI_RECORD_DEBUG`` e imprime o arquivo ``FAKE_CLI_PROMPT_INPUT``
  (padrão ``fixtures/cli/codex_prompt_input_sem_ferramentas.json``). No ``exec``, o registro traz
  também os arquivos de ``-c model_instructions_file=``, ``-c model_catalog_json=`` e
  ``--output-schema``.
- ``serve --port N``: servidor HTTP mínimo; ``/global/health`` exige a senha de
  ``OPENCODE_SERVER_PASSWORD``. Roda até ser encerrado.
- Senão (``-p``): lê a stdin e imprime as linhas de ``FAKE_CLI_FIXTURE`` (uma a uma, com
  ``FAKE_CLI_DELAY`` segundos entre elas), espera ``FAKE_CLI_SLEEP`` segundos, escreve
  ``FAKE_CLI_STDERR`` na stderr e sai com ``FAKE_CLI_EXIT``.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures" / "cli"


def record(extra: dict) -> None:
    path = os.environ.get("FAKE_CLI_RECORD")
    if not path:
        return
    argv = sys.argv[1:]
    system = None
    if "--system-prompt-file" in argv:
        system = Path(argv[argv.index("--system-prompt-file") + 1]).read_text(encoding="utf-8")
    codex = codex_files(argv)
    if codex.get("instructions") is not None:
        system = codex["instructions"]
    data = {
        "argv": argv,
        "cwd": os.getcwd(),
        "cwd_entries": sorted(os.listdir(os.getcwd())),
        "system": system,
        "env": {k: v for k, v in os.environ.items() if k.startswith(("OPENCODE_", "HENDURAN_"))},
        "pid": os.getpid(),
        "codex": codex,
        **extra,
    }
    Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def codex_files(argv: list[str]) -> dict:
    """Arquivos passados ao ``codex`` por ``-c chave="caminho"`` e ``--output-schema``."""
    out: dict = {}
    for index, arg in enumerate(argv[:-1]):
        if arg != "-c":
            continue
        key, _, value = argv[index + 1].partition("=")
        if key in ("model_instructions_file", "model_catalog_json"):
            text = Path(json.loads(value)).read_text(encoding="utf-8")
            out["instructions" if key == "model_instructions_file" else "catalog"] = (
                text if key == "model_instructions_file" else json.loads(text))
    if "--output-schema" in argv:
        out["schema"] = json.loads(Path(argv[argv.index("--output-schema") + 1]).read_text(encoding="utf-8"))
    return out


def serve(port: int) -> None:
    password = os.environ.get("OPENCODE_SERVER_PASSWORD", "")
    expected = "Basic " + base64.b64encode(f"opencode:{password}".encode()).decode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.headers.get("Authorization") != expected:
                self.send_response(401)
                self.end_headers()
                return
            body = json.dumps({"healthy": True, "version": "1.19.6"}).encode()
            self.send_response(200 if self.path == "/global/health" else 404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            pass

    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


def main() -> int:
    args = sys.argv[1:]
    if args == ["--version"]:
        print(os.environ.get("FAKE_CLI_VERSION", "2.1.332 (Claude Code)"), flush=True)
        return 0
    if args[:2] == ["auth", "status"]:
        text = os.environ.get("FAKE_CLI_AUTH", '{"loggedIn": true}')
        print(text, flush=True)
        return 0 if json.loads(text).get("loggedIn") else 1
    if args == ["models"]:
        text = os.environ.get("FAKE_CLI_MODELS", "opencode/big-pickle" + chr(10) + "openai/gpt-teste")
        print(text, flush=True)
        return 0
    if args[:2] == ["login", "status"]:
        text = os.environ.get("FAKE_CLI_LOGIN", "Logged in using ChatGPT")
        sys.stderr.write(text + chr(10))
        return 1 if "not logged in" in text.lower() else 0
    if args[:2] == ["debug", "models"]:
        sys.stdout.write(Path(os.environ.get("FAKE_CLI_CODEX_MODELS", str(FIXTURES / "codex_models.json")))
                         .read_text(encoding="utf-8"))
        return 0
    if args[:2] == ["debug", "prompt-input"]:
        debug = os.environ.get("FAKE_CLI_RECORD_DEBUG")
        if debug:
            Path(debug).write_text(json.dumps({"argv": args, "codex_home": os.environ.get("CODEX_HOME"),
                                               "codex": codex_files(args)}, ensure_ascii=False), encoding="utf-8")
        default = FIXTURES / "codex_prompt_input_sem_ferramentas.json"
        sys.stdout.write(Path(os.environ.get("FAKE_CLI_PROMPT_INPUT", str(default))).read_text(encoding="utf-8"))
        return 0
    if args[:1] == ["serve"]:
        record({})
        serve(int(args[args.index("--port") + 1]))
        return 0
    stdin = sys.stdin.buffer.read().decode("utf-8")
    record({"stdin": stdin})
    fixture = os.environ.get("FAKE_CLI_FIXTURE")
    delay = float(os.environ.get("FAKE_CLI_DELAY", "0"))
    if fixture:
        for line in Path(fixture).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            sys.stdout.buffer.write(line.encode("utf-8") + b"\n")
            sys.stdout.flush()
            if delay:
                time.sleep(delay)
    time.sleep(float(os.environ.get("FAKE_CLI_SLEEP", "0")))
    sys.stderr.write(os.environ.get("FAKE_CLI_STDERR", ""))
    return int(os.environ.get("FAKE_CLI_EXIT", "0"))


if __name__ == "__main__":
    sys.exit(main())
