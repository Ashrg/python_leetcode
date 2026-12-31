from __future__ import annotations

import random
from typing import Callable, Optional, TypeVar

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    RateLimitError,
)

from react_agent.runtime.context import CancellationToken, RunCancelledError

T = TypeVar("T")


def is_context_length_error(exc: Exception) -> bool:
    """判断异常是否属于上下文超长错误。"""
    text = str(exc).lower()
    if "context_length_exceeded" in text or "maximum context length" in text:
        return True
    code = getattr(exc, "code", None)
    return code == "context_length_exceeded"


def is_transient_llm_error(exc: Exception) -> bool:
    """判断异常是否属于可重试的瞬时网络/限流/5xx 错误。"""
    if isinstance(exc, (RateLimitError, APITimeoutError, APIConnectionError, InternalServerError)):
        return True
    status_code = getattr(exc, "status_code", None)
    return isinstance(status_code, int) and (status_code == 429 or status_code >= 500)


def call_llm_with_retry(
    call_fn: Callable[[], T],
    *,
    max_retries: int = 3,
    base_delay: float = 1.0,
    cancel_token: Optional[CancellationToken] = None,
    on_retry_scheduled: Optional[Callable[[int, int, float, Exception], None]] = None,
    on_error: Optional[Callable[[Exception], bool]] = None,
) -> T:
    """带分类重试、中间件错误自愈与取消感知的 LLM 调用器。"""
    attempt = 0

    while True:
        if cancel_token is not None and cancel_token.is_cancelled:
            raise RunCancelledError(cancel_token.reason or "用户中断")

        try:
            return call_fn()
        except Exception as exc:  # noqa: BLE001 — 分类处理自愈错误与瞬时错误
            if on_error is not None and on_error(exc):
                continue

            if is_transient_llm_error(exc) and attempt < max_retries:
                attempt += 1
                delay = base_delay * (2 ** (attempt - 1))
                if delay > 0:
                    delay += random.uniform(0.0, min(0.3, delay * 0.25))
                if on_retry_scheduled is not None:
                    on_retry_scheduled(attempt, max_retries, delay, exc)
                if delay > 0:
                    if cancel_token is not None:
                        if cancel_token.wait(delay):
                            raise RunCancelledError(cancel_token.reason or "用户中断") from exc
                    else:
                        import time
                        time.sleep(delay)
                continue

            raise
