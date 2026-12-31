from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Union


@dataclass(frozen=True)
class TurnStarted:
    session_id: str
    user_input: str


@dataclass(frozen=True)
class StepStarted:
    step: int
    max_steps: int


@dataclass(frozen=True)
class ContextCompacted:
    level: Literal["micro", "summary", "emergency"]
    tokens_before: int
    tokens_after: int
    archived_tool_count: int = 0
    summary_round: int = 0


@dataclass(frozen=True)
class LLMRetryScheduled:
    attempt: int
    max_retries: int
    delay_seconds: float
    error_type: str


@dataclass(frozen=True)
class TextDelta:
    step: int
    delta: str


@dataclass(frozen=True)
class PlanItem:
    id: str
    title: str
    status: Literal["pending", "in_progress", "done", "skipped"]


@dataclass(frozen=True)
class PlanUpdated:
    step: int
    items: tuple[PlanItem, ...]


@dataclass(frozen=True)
class ToolApprovalRequested:
    step: int
    call_id: str
    tool_name: str
    risk_level: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolCallStarted:
    step: int
    call_id: str
    tool_name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolCallFinished:
    step: int
    call_id: str
    tool_name: str
    ok: bool
    duration_ms: int
    output_preview: str


@dataclass(frozen=True)
class TurnFinished:
    status: Literal["completed", "interrupted", "budget_exceeded", "doom_loop", "error"]
    final_reply: str
    steps: int
    total_prompt_tokens: int
    total_completion_tokens: int


RuntimeEvent = Union[
    TurnStarted,
    StepStarted,
    ContextCompacted,
    LLMRetryScheduled,
    TextDelta,
    PlanUpdated,
    ToolApprovalRequested,
    ToolCallStarted,
    ToolCallFinished,
    TurnFinished,
]
