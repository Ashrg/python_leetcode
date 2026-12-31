from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CompactionReport:
    """一次上下文预算检查/压缩的结果报告。"""

    level: str  # "none" | "micro" | "summary" | "emergency"
    tokens_before: int
    tokens_after: int
    archived_tool_count: int = 0
    summary_round: int = 0
