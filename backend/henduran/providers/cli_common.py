"""Peças comuns aos provedores por CLI (ADR-081): Claude Code, OpenCode e Codex.

- **Pasta temporária vazia** por chamada (ou por servidor): o CLI nunca roda na pasta do app nem
  da Jornada.
- **Histórico serializado:** os CLIs recebem um único texto de entrada; as mensagens do motor que
  não são de sistema vão em ordem, com o papel marcado (ADR-081, item 3).
- **Processo filho:** sem janela, com a entrada pela stdin (fora da linha de comando, que tem limite
  de tamanho no Windows), as linhas da saída lidas por uma thread e entregues ao laço assíncrono.
  Cancelar, estourar o tempo ou sair do gerador **encerra o processo e a árvore** (``taskkill /T``).
- **Medição** (ADR-080, item 4): o uso de tokens informado pelo CLI vai para o mesmo
  ``LAST_USAGE`` do cliente local, na forma ``{"prompt_tokens", "completion_tokens"}``.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

from henduran.providers.base import ChatMessage, ProviderUnavailable

log = logging.getLogger("henduran.providers.cli")

CREATE_NO_WINDOW = 0x08000000
SPAWN_FLAGS = CREATE_NO_WINDOW if os.name == "nt" else 0
STDERR_KEEP = 4000  # caracteres finais da stderr guardados para a mensagem de erro
NEUTRAL_SYSTEM = "Responda à mensagem do usuário."

# Códigos estáveis de ``ProviderUnavailable`` dos provedores por CLI.
CODE_NOT_FOUND = "cli_not_found"
CODE_OUTDATED = "cli_outdated"
CODE_NOT_LOGGED_IN = "cli_not_logged_in"
CODE_QUOTA = "cli_quota"
CODE_TIMEOUT = "cli_timeout"
CODE_ERROR = "cli_error"

Popen = Callable[..., subprocess.Popen]


# ------------------------------------------------------------------ binário e versão
def resolve_binary(name: str, env_var: str, *, npm_globs: tuple[str, ...] = ()) -> str | None:
    """Caminho do executável do CLI: ``env_var`` se definida, senão o ``PATH``.

    Atalhos ``.cmd``/``.bat`` do npm são trocados pelo ``.exe`` real que eles chamam (o Windows
    passaria os argumentos pelo ``cmd.exe``, com outra regra de aspas). Sem ``.exe``, nada é usado.
    ``npm_globs`` dá outros lugares do ``.exe`` (relativos à pasta do atalho) para pacotes que não
    seguem o padrão ``node_modules/<nome>-ai/bin/<nome>.exe``.
    """
    explicit = os.environ.get(env_var, "").strip()
    found = explicit or shutil.which(name)
    if not found:
        return None
    path = Path(found)
    if explicit and not path.exists():
        return None
    if path.suffix.lower() in (".cmd", ".bat"):
        candidate = path.parent / "node_modules" / f"{name}-ai" / "bin" / f"{name}.exe"
        if candidate.exists():
            return str(candidate)
        for pattern in npm_globs:
            found_exe = sorted(path.parent.glob(pattern))
            if found_exe:
                return str(found_exe[0])
        return None
    return str(path)


def parse_version(text: str) -> tuple[int, ...] | None:
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(g) for g in match.groups()) if match else None


def version_text(version: tuple[int, ...]) -> str:
    return ".".join(str(n) for n in version)


def run_quick(
    argv: list[str], *, timeout: float = 30.0, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    """Comando curto e sem gasto de cota (versão, estado do login), sem janela, numa pasta temporária."""
    work = WorkDir()
    try:
        return subprocess.run(
            argv, capture_output=True, timeout=timeout, cwd=str(work.cwd),
            env=env if env is not None else child_env(),
            stdin=subprocess.DEVNULL, creationflags=SPAWN_FLAGS, check=False,
        )
    finally:
        work.remove()


def child_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Ambiente do CLI: o do serviço, sem o token do Henduran nem a chave do motor local."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("HENDURAN_TOKEN", "LLAMA_API_KEY")}
    env.update(extra or {})
    return env


# ------------------------------------------------------------------ mensagens
ROLE_LABELS = {"user": "usuário", "assistant": "assistente"}
HISTORY_HEADER = "[Conversa até aqui, em ordem. Cada mensagem traz o papel de quem a escreveu.]"
HISTORY_FOOTER = "[Responda agora, como assistente, à última mensagem do usuário.]"


def _escape(text: str) -> str:
    return text.replace("</mensagem>", "</ mensagem>")


def serialize_messages(messages: list[ChatMessage]) -> tuple[str, str]:
    """``(sistema, entrada)``: as mensagens de sistema juntas e o resto num único texto.

    Uma única mensagem do usuário vai como está; com histórico, cada mensagem vai marcada com o
    papel (``<mensagem papel="usuário">``), em ordem, e a última fica depois do aviso de resposta.
    """
    system = "\n\n".join(m.get("content", "") for m in messages if m.get("role") == "system").strip()
    rest = [m for m in messages if m.get("role") != "system"]
    if not rest:
        return system, ""
    if len(rest) == 1 and rest[0].get("role") == "user":
        return system, rest[0].get("content", "")

    def block(m: ChatMessage) -> str:
        role = ROLE_LABELS.get(m.get("role", ""), m.get("role", "") or "usuário")
        return f'<mensagem papel="{role}">\n{_escape(m.get("content", ""))}\n</mensagem>'

    *history, last = rest
    parts = [HISTORY_HEADER, *(block(m) for m in history), HISTORY_FOOTER, block(last)]
    return system, "\n\n".join(parts)


# ------------------------------------------------------------------ medição
def record_usage(prompt_tokens: int | None, completion_tokens: int | None) -> dict | None:
    """Grava o uso no ``LAST_USAGE`` da tarefa atual (lido por ``run_fill``); ``None`` se não há dados."""
    from henduran.ai.llm_client import LAST_USAGE

    if not isinstance(prompt_tokens, int) or not isinstance(completion_tokens, int):
        LAST_USAGE.set(None)
        return None
    usage = {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}
    LAST_USAGE.set(usage)
    return usage


# ------------------------------------------------------------------ espera com cancelamento
async def race(aw: Awaitable[Any], cancel: asyncio.Event | None, deadline: float | None) -> tuple[str, Any]:
    """``("value", resultado)``, ``("cancel", None)`` ou ``("timeout", None)``.

    Exceções de ``aw`` sobem; nos outros casos ``aw`` é cancelado.
    """
    loop = asyncio.get_running_loop()
    task = asyncio.ensure_future(aw)
    waiters: set[asyncio.Future] = {task}
    cancel_wait = asyncio.ensure_future(cancel.wait()) if cancel is not None else None
    if cancel_wait is not None:
        waiters.add(cancel_wait)
    timeout = None if deadline is None else max(0.0, deadline - loop.time())
    try:
        done, _ = await asyncio.wait(waiters, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
    except BaseException:
        task.cancel()
        raise
    finally:
        if cancel_wait is not None:
            cancel_wait.cancel()
    if task in done:
        return "value", task.result()
    task.cancel()
    with contextlib.suppress(BaseException):
        await task
    return ("cancel" if cancel is not None and cancel.is_set() else "timeout"), None


# ------------------------------------------------------------------ processo
def kill_tree(proc: subprocess.Popen) -> None:
    """Encerra o processo e os filhos dele (``taskkill /T /F`` no Windows)."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True, creationflags=SPAWN_FLAGS, check=False, timeout=10,
            )
    if proc.poll() is None:
        with contextlib.suppress(OSError):
            proc.kill()
    with contextlib.suppress(subprocess.TimeoutExpired, OSError):
        proc.wait(5)


class WorkDir:
    """Pasta temporária própria: ``trabalho/`` (vazia, cwd do CLI) e ``entrada/`` (arquivos passados)."""

    def __init__(self, prefix: str = "henduran-cli-") -> None:
        self.root = Path(tempfile.mkdtemp(prefix=prefix))
        self.cwd = self.root / "trabalho"
        self.inputs = self.root / "entrada"
        self.cwd.mkdir()
        self.inputs.mkdir()

    def write(self, name: str, text: str) -> Path:
        path = self.inputs / name
        path.write_text(text, encoding="utf-8")
        return path

    def remove(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


STALE_PREFIXES = ("henduran-opencode-", "henduran-cli-")
STALE_MIN_AGE_S = 300.0


def clean_stale_workdirs(root: Path | None = None, *, min_age: float = STALE_MIN_AGE_S) -> int:
    """Apaga pastas temporárias do Henduran deixadas por uma queda do serviço; devolve quantas.

    Só pastas com os prefixos do Henduran, com mais de ``min_age`` segundos e que **nenhum processo
    usa**: a pasta é renomeada antes de apagar, e o Windows recusa renomear uma pasta que seja a pasta
    atual de um processo ou tenha arquivo aberto (o ``opencode serve`` de outra instância, por exemplo).
    """
    import time

    base = Path(root) if root is not None else Path(tempfile.gettempdir())
    removed = 0
    try:
        entries = list(base.iterdir())
    except OSError:
        return 0
    now = time.time()
    for entry in entries:
        if not entry.name.startswith(STALE_PREFIXES) or entry.name.endswith(".apagando"):
            continue
        try:
            if not entry.is_dir() or entry.is_symlink() or now - entry.stat().st_mtime < min_age:
                continue
            doomed = entry.with_name(entry.name + ".apagando")
            entry.rename(doomed)  # falha se algum processo ainda usa a pasta
        except OSError:
            continue
        shutil.rmtree(doomed, ignore_errors=True)
        removed += 1
    return removed


class CliProcess:
    """Um processo do CLI com a entrada na stdin e a saída lida linha a linha.

    ``lines`` entrega as linhas (texto UTF-8, sem a quebra) até o fim da saída, ``cancel`` ou
    ``deadline``; em todos os casos, ao sair, o processo é encerrado se ainda estiver vivo.
    """

    def __init__(self, argv: list[str], *, cwd: Path, stdin_text: str, env: dict[str, str] | None = None,
                 popen: Popen = subprocess.Popen) -> None:
        self.argv = argv
        self.cwd = cwd
        self.stdin_text = stdin_text
        self.env = env if env is not None else child_env()
        self._popen = popen
        self.proc: subprocess.Popen | None = None
        self.outcome = "running"  # "eof", "cancel" ou "timeout"
        self._stderr: list[str] = []

    @property
    def stderr(self) -> str:
        return "".join(self._stderr)[-STDERR_KEEP:]

    def returncode(self) -> int | None:
        return None if self.proc is None else self.proc.poll()

    def _start(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue) -> None:
        try:
            self.proc = self._popen(
                self.argv, cwd=str(self.cwd), env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, creationflags=SPAWN_FLAGS,
            )
        except FileNotFoundError as exc:
            raise ProviderUnavailable(f"O executável do CLI não foi encontrado: {self.argv[0]}", CODE_NOT_FOUND) from exc
        except OSError as exc:
            raise ProviderUnavailable(f"Não foi possível iniciar o CLI ({exc.__class__.__name__}).", CODE_ERROR) from exc
        proc = self.proc

        def post(item: str | None) -> None:
            with contextlib.suppress(RuntimeError):  # laço já fechado
                loop.call_soon_threadsafe(queue.put_nowait, item)

        def write_stdin() -> None:
            with contextlib.suppress(OSError, ValueError):
                assert proc.stdin is not None
                proc.stdin.write(self.stdin_text.encode("utf-8"))
            with contextlib.suppress(OSError, ValueError):
                proc.stdin.close()  # type: ignore[union-attr]

        def read_stdout() -> None:
            assert proc.stdout is not None
            with contextlib.suppress(OSError, ValueError):
                for raw in proc.stdout:
                    post(raw.decode("utf-8", "replace").rstrip("\r\n"))
            post(None)

        def read_stderr() -> None:
            assert proc.stderr is not None
            with contextlib.suppress(OSError, ValueError):
                for raw in proc.stderr:
                    self._stderr.append(raw.decode("utf-8", "replace"))
                    if len(self._stderr) > 200:
                        del self._stderr[:100]

        for target in (write_stdin, read_stdout, read_stderr):
            threading.Thread(target=target, daemon=True, name=f"cli-{target.__name__}").start()

    async def lines(self, cancel: asyncio.Event | None, deadline: float | None) -> AsyncIterator[str]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        self._start(loop, queue)
        try:
            while True:
                if cancel is not None and cancel.is_set():
                    self.outcome = "cancel"
                    return
                kind, line = await race(queue.get(), cancel, deadline)
                if kind != "value":
                    self.outcome = kind
                    return
                if line is None:
                    self.outcome = "eof"
                    return
                yield line
        finally:
            self.close()

    def close(self) -> None:
        if self.proc is not None:
            kill_tree(self.proc)

    async def wait(self, timeout: float = 10.0) -> int | None:
        if self.proc is None:
            return None
        with contextlib.suppress(subprocess.TimeoutExpired):
            return await asyncio.to_thread(self.proc.wait, timeout)
        return self.proc.poll()


__all__ = [
    "CODE_ERROR", "CODE_NOT_FOUND", "CODE_NOT_LOGGED_IN", "CODE_OUTDATED", "CODE_QUOTA", "CODE_TIMEOUT",
    "CliProcess", "NEUTRAL_SYSTEM", "SPAWN_FLAGS", "WorkDir", "child_env", "clean_stale_workdirs", "kill_tree",
    "parse_version",
    "race", "record_usage", "resolve_binary", "run_quick", "serialize_messages", "version_text",
]
