from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Union

from react_agent.runtime.context import RunContext, ToolCallRequest, ToolDecision
from react_agent.runtime.middleware import RuntimeMiddleware
from react_agent.tools.file_guard import atomic_write_text
from react_agent.tools.tools import Tool, ToolResult

_SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9_.\-]+")


def _safe_filename(raw: str, fallback: str = "item") -> str:
    cleaned = _SAFE_FILENAME_RE.sub("_", raw.strip()).strip("._")
    return cleaned[:80] or fallback


class ToolOutputSpilloverMiddleware(RuntimeMiddleware):
    """超大工具输出落盘中间件：完整原文写入磁盘，上下文保留头+尾预览与文件路径引用。"""

    def __init__(
        self,
        spillover_dir: Union[str, Path] = "./memory/tool_outputs",
        *,
        max_chars: int = 6000,
        head_chars: int = 2500,
        tail_chars: int = 1500,
    ) -> None:
        self.spillover_dir = Path(spillover_dir).resolve()
        self.max_chars = max(500, max_chars)
        self.head_chars = max(100, head_chars)
        self.tail_chars = max(100, tail_chars)

    def after_tool_call(
        self, ctx: RunContext, req: ToolCallRequest, result: ToolResult
    ) -> ToolResult:
        raw = result.output or ""
        if len(raw) <= self.max_chars:
            return result

        safe_sid = _safe_filename(ctx.session_id, "session")
        safe_cid = _safe_filename(req.call_id, f"step{req.step}")
        out_path = self.spillover_dir / f"{safe_sid}_{safe_cid}.txt"
        try:
            atomic_write_text(out_path, raw, encoding="utf-8")
            top_banner = f"[超大输出已落盘: {out_path} | 原长 {len(raw)} 字符]\n"
            saved_hint = (
                f"完整原文已保存至: {out_path}，"
                "如需查看细节可调用 read_file（支持 start_line/end_line 分段读取）或 grep_search"
            )
        except OSError as exc:
            top_banner = ""
            saved_hint = f"落盘失败({exc})，仅保留头尾片段"

        head_len = min(self.head_chars, len(raw) // 2)
        tail_len = min(self.tail_chars, len(raw) - head_len)
        omitted = max(0, len(raw) - head_len - tail_len)
        compact = (
            f"{top_banner}"
            f"{raw[:head_len]}\n\n"
            f"... [工具 '{req.tool_name}' 输出过长（原长 {len(raw)} 字符，中间省略 {omitted} 字符）；"
            f"{saved_hint}] ...\n\n"
            f"{raw[-tail_len:] if tail_len > 0 else ''}"
        )
        return ToolResult(
            ok=result.ok,
            output=compact,
            error_code=result.error_code,
        )


class TraceLoggingMiddleware(RuntimeMiddleware):
    """结构化 JSONL 审计轨迹日志中间件：记录每轮步数、LLM 用量、工具耗时/成败与最终状态。"""

    def __init__(
        self,
        trace_dir: Union[str, Path] = "./traces",
        *,
        model_name: str = "",
    ) -> None:
        self.trace_dir = Path(trace_dir)
        self.model_name = model_name
        self._lock = threading.Lock()
        self._tool_starts: dict[str, float] = {}

    def _trace_path(self, session_id: str) -> Path:
        return self.trace_dir / f"{_safe_filename(session_id, 'session')}.jsonl"

    def _write_record(self, session_id: str, record: dict[str, Any]) -> None:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "session_id": session_id,
            **record,
        }
        line = json.dumps(payload, ensure_ascii=False) + "\n"
        path = self._trace_path(session_id)
        with self._lock:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write(line)
            except OSError:
                # 审计写盘失败不阻塞主流程
                return

    def before_turn(self, ctx: RunContext, user_input: str) -> None:
        self._tool_starts.clear()
        self._write_record(
            ctx.session_id,
            {
                "event": "turn_started",
                "model": self.model_name,
                "user_input_preview": user_input[:200],
            },
        )

    def after_llm_call(self, ctx: RunContext, response: Any) -> None:
        usage = getattr(response, "usage", None)
        choice = response.choices[0] if getattr(response, "choices", None) else None
        tool_calls = getattr(getattr(choice, "message", None), "tool_calls", None) or []
        self._write_record(
            ctx.session_id,
            {
                "event": "llm_called",
                "step": ctx.step,
                "model": self.model_name,
                "finish_reason": getattr(choice, "finish_reason", None),
                "tool_call_count": len(tool_calls),
                "prompt_tokens": getattr(usage, "prompt_tokens", None) if usage else None,
                "completion_tokens": getattr(usage, "completion_tokens", None) if usage else None,
            },
        )

    def before_tool_call(
        self, ctx: RunContext, req: ToolCallRequest, tool: Tool
    ) -> ToolDecision:
        self._tool_starts[req.call_id] = time.monotonic()
        return ToolDecision(allow=True)

    def after_tool_call(
        self, ctx: RunContext, req: ToolCallRequest, result: ToolResult
    ) -> ToolResult:
        started = self._tool_starts.pop(req.call_id, None)
        duration_ms = int((time.monotonic() - started) * 1000) if started is not None else 0
        self._write_record(
            ctx.session_id,
            {
                "event": "tool_called",
                "step": req.step,
                "call_id": req.call_id,
                "tool_name": req.tool_name,
                "ok": result.ok,
                "error_code": result.error_code,
                "duration_ms": duration_ms,
                "output_chars": len(result.output or ""),
            },
        )
        return result

    def on_llm_error(self, ctx: RunContext, exc: Exception) -> bool:
        self._write_record(
            ctx.session_id,
            {
                "event": "llm_error",
                "step": ctx.step,
                "error_type": type(exc).__name__,
                "error": str(exc)[:300],
            },
        )
        return False

    def after_turn(self, ctx: RunContext, status: str, final_reply: str) -> None:
        plan = ctx.metadata.get("plan")
        self._write_record(
            ctx.session_id,
            {
                "event": "turn_finished",
                "status": status,
                "steps": ctx.step,
                "total_prompt_tokens": ctx.total_prompt_tokens,
                "total_completion_tokens": ctx.total_completion_tokens,
                "elapsed_ms": int((time.monotonic() - ctx.started_at) * 1000),
                "plan_items": len(plan) if isinstance(plan, list) else 0,
                "reply_preview": final_reply[:200],
            },
        )
