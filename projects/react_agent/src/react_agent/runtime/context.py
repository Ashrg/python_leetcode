from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from react_agent.runtime.events import RuntimeEvent
from react_agent.tools.tools import Tool


class TurnState(str, Enum):
    """显式执行状态机状态。"""

    IDLE = "idle"
    PRE_STEP = "pre_step"
    LLM_CALLING = "llm_calling"
    TOOL_APPROVAL = "tool_approval"
    TOOL_EXECUTING = "tool_executing"
    COMPLETED = "completed"
    INTERRUPTED = "interrupted"
    ABORTED = "aborted"
    FAILED = "failed"


class RunCancelledError(Exception):
    """内部控制流异常：表示当前 Turn 已被 CancellationToken 优雅取消。"""


@dataclass
class RunBudget:
    """单轮 ReAct 运行预算（防失控、防死循环烧钱）。"""

    max_steps: int = 15
    max_total_tokens: int = 120_000
    max_wall_seconds: float = 300.0
    max_consecutive_tool_errors: int = 4


class CancellationToken:
    """线程安全的优雅中断令牌，用于安全中止 LLM 重试、工具调度与 CLI Ctrl+C。"""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._reason: str = ""

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    @property
    def reason(self) -> str:
        return self._reason

    def cancel(self, reason: str = "用户中断") -> None:
        self._reason = reason
        self._event.set()

    def reset(self) -> None:
        self._reason = ""
        self._event.clear()

    def wait(self, timeout: float) -> bool:
        """可被取消唤醒的等待，返回 True 表示在等待期间收到取消信号。"""
        return self._event.wait(timeout=timeout)


@dataclass(frozen=True)
class ToolCallRequest:
    """单次工具调用请求的结构化描述。"""

    step: int
    call_id: str
    tool_name: str
    raw_args: str
    parsed_args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolDecision:
    """工具权限/前置拦截的判定结果。"""

    allow: bool
    reason: str = ""
    error_code: str = "policy_denied"


@dataclass
class RunContext:
    """单轮或会话级执行上下文；收拢状态并预留 Subagent 隔离 fork 能力。"""

    session_id: str
    messages: list[dict]
    tools: dict[str, Tool]
    budget: RunBudget = field(default_factory=RunBudget)
    cancel_token: CancellationToken = field(default_factory=CancellationToken)
    state: TurnState = TurnState.IDLE
    step: int = 0
    started_at: float = field(default_factory=time.monotonic)
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    _events: list[RuntimeEvent] = field(default_factory=list, repr=False)
    _token_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def total_tokens(self) -> int:
        with self._token_lock:
            return self.total_prompt_tokens + self.total_completion_tokens

    def add_token_usage(self, prompt_tokens: int = 0, completion_tokens: int = 0) -> None:
        """线程安全地累加 Token 消耗（供主循环与并发子 Agent 共同回账）。"""
        with self._token_lock:
            if prompt_tokens > 0:
                self.total_prompt_tokens += prompt_tokens
            if completion_tokens > 0:
                self.total_completion_tokens += completion_tokens

    def tool_schemas(self) -> list[dict[str, Any]]:
        return [tool.get_openai_schema() for tool in self.tools.values()]

    def emit(self, event: RuntimeEvent) -> None:
        self._events.append(event)

    def drain_events(self) -> list[RuntimeEvent]:
        if not self._events:
            return []
        drained = list(self._events)
        self._events.clear()
        return drained

    def reset_turn_counters(self) -> None:
        self.state = TurnState.IDLE
        self.step = 0
        self.started_at = time.monotonic()
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.metadata.pop("abort_reason", None)
        self.metadata.pop("abort_status", None)
        self._events.clear()

    def fork(
        self,
        *,
        session_id: Optional[str] = None,
        system_prompt: Optional[str] = None,
        tools: Optional[dict[str, Tool]] = None,
        budget: Optional[RunBudget] = None,
    ) -> RunContext:
        """派生隔离的子上下文（预留给未来只读 ExploreSubagent 等场景）。"""
        init_messages = [{"role": "system", "content": system_prompt}] if system_prompt else []
        return RunContext(
            session_id=session_id or f"{self.session_id}:sub",
            messages=init_messages,
            tools=dict(tools) if tools is not None else dict(self.tools),
            budget=budget or RunBudget(max_steps=min(8, self.budget.max_steps)),
            cancel_token=self.cancel_token,
        )
