"""Execução do Narrador que preenche dados (ADR-077, item 3) e dos agentes internos (ADR-080): provedor,
novas tentativas, tempo limite, cancelamento e medição.

O plano vem de :func:`henduran.narrative.fill.prepare` (ou do ``prepare`` de um agente, como o
extrator do Quadro e o Criador de NPCs). A resposta do provedor é validada pelo motor
(``plan.parse``); resposta inválida faz o serviço pedir de novo, com o motivo, até ``retries``
vezes (padrão :data:`henduran.narrative.scene.RETRIES`), e depois levanta ``ProposalRejected``. Erros
do provedor (``ProviderUnavailable`` e outros) sobem sem contar como tentativa. **Nada é gravado.**

**Medição** (ADR-080, item 4): com ``metrics`` (um dicionário), o serviço registra ali o tempo, as
chamadas ao provedor (tentativas) e os tokens de entrada e de saída. Os tokens vêm do servidor
quando ele informa (``usage`` do ``llama-server``); senão, são estimados (um token a cada 4
caracteres) e ``tokens_estimated`` fica ``True``. :func:`log_metrics` escreve a linha do log.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from typing import Any

from henduran.narrative import scene as engine
from henduran.narrative.fill import FillPlan
from henduran.providers.base import ChatMessage, NarratorProvider

FILL_TIMEOUT_S = 120.0  # tempo limite do pedido inteiro (todas as tentativas)
CHARS_PER_TOKEN = 4  # estimativa quando o provedor não informa os tokens

log = logging.getLogger("henduran.services.agents")


class FillTimeout(Exception):
    """O Narrador não respondeu dentro do tempo limite."""

    code = "tempo_esgotado"

    def __init__(self) -> None:
        super().__init__("O Narrador demorou demais para responder. Nada mudou; tente de novo.")


def _estimate(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN) if text else 0


def _usage() -> dict | None:
    try:
        from henduran.ai.llm_client import LAST_USAGE
    except ImportError:  # pragma: no cover — o cliente sempre existe no app
        return None
    return LAST_USAGE.get()


def new_metrics() -> dict[str, Any]:
    return {"attempts": 0, "tokens_in": 0, "tokens_out": 0, "tokens_estimated": False, "elapsed_s": 0.0}


async def run_fill(
    provider: NarratorProvider,
    plan: FillPlan,
    cancel: asyncio.Event,
    *,
    timeout: float = FILL_TIMEOUT_S,
    retries: int = engine.RETRIES,
    metrics: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """O resultado validado, ou ``None`` se ``cancel`` foi acionado antes do fim."""
    started = time.monotonic()

    async def complete(messages: list[ChatMessage]) -> str:
        try:
            from henduran.ai.llm_client import LAST_USAGE

            LAST_USAGE.set(None)
        except ImportError:  # pragma: no cover
            pass
        raw = await provider.complete(messages, json_schema=plan.schema)
        if metrics is not None:
            metrics["attempts"] += 1
            usage = _usage()
            prompt = usage.get("prompt_tokens") if usage else None
            completion = usage.get("completion_tokens") if usage else None
            if isinstance(prompt, int) and isinstance(completion, int):
                metrics["tokens_in"] += prompt
                metrics["tokens_out"] += completion
            else:
                metrics["tokens_estimated"] = True
                metrics["tokens_in"] += _estimate("".join(m.get("content", "") for m in messages))
                metrics["tokens_out"] += _estimate(raw or "")
        return raw

    async def attempt() -> Any:
        # O pedido só é criado quando a tarefa começa: cancelada antes disso, nada fica sem aguardar.
        return await asyncio.wait_for(engine.request_valid(complete, plan.messages, plan.parse, retries=retries),
                                      timeout)

    work = asyncio.ensure_future(attempt())
    waiter = asyncio.ensure_future(cancel.wait())
    try:
        await asyncio.wait({work, waiter}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        waiter.cancel()
        if not work.done():
            work.cancel()
        if metrics is not None:
            metrics["elapsed_s"] = time.monotonic() - started
    if cancel.is_set() and (work.cancelled() or not work.done() or work.exception() is not None):
        return None
    try:
        return work.result()
    except TimeoutError as exc:
        raise FillTimeout() from exc


def log_metrics(agent: str, metrics: dict[str, Any], outcome: str) -> None:
    """Uma linha de log por chamada de agente: tempo, tentativas e tokens (ADR-080, item 4)."""
    log.info(
        "agente %s: %s em %.2f s, %d chamada(s) ao modelo, tokens de entrada %d e de saída %d%s",
        agent,
        outcome,
        metrics.get("elapsed_s", 0.0),
        metrics.get("attempts", 0),
        metrics.get("tokens_in", 0),
        metrics.get("tokens_out", 0),
        " (estimados)" if metrics.get("tokens_estimated") else "",
    )


__all__ = ["CHARS_PER_TOKEN", "FILL_TIMEOUT_S", "FillTimeout", "log_metrics", "new_metrics", "run_fill"]
