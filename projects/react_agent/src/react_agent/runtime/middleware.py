from __future__ import annotations

import json
import time
from collections import deque
from typing import Any, Optional

from react_agent.memory.service import MemoryService
from react_agent.runtime.context import RunContext, ToolCallRequest, ToolDecision
from react_agent.runtime.events import ContextCompacted
from react_agent.runtime.policy import PermissionPolicy
from react_agent.runtime.retry import is_context_length_error
from react_agent.tools.tools import Tool, ToolResult


def normalize_tool_signature(tool_name: str, raw_args: str) -> tuple[str, str]:
    """将工具调用规范化为签名，用于死循环（Doom Loop）检测。"""
    try:
        parsed = json.loads(raw_args) if raw_args and raw_args.strip() else {}
        canonical = json.dumps(parsed, sort_keys=True, ensure_ascii=False)
    except (json.JSONDecodeError, TypeError):
        canonical = str(raw_args).strip()
    return (tool_name, canonical)


class RuntimeMiddleware:
    """可插拔 Runtime 中间件基类，子类按需覆写生命周期钩子。"""

    def before_turn(self, ctx: RunContext, user_input: str) -> None:
        return None

    def before_llm_call(self, ctx: RunContext) -> Optional[str]:
        """返回非空字符串表示要求中止本轮任务（如预算超限）。"""
        return None

    def after_llm_call(self, ctx: RunContext, response: Any) -> None:
        return None

    def before_tool_call(
        self, ctx: RunContext, req: ToolCallRequest, tool: Tool
    ) -> ToolDecision:
        return ToolDecision(allow=True)

    def after_tool_call(
        self, ctx: RunContext, req: ToolCallRequest, result: ToolResult
    ) -> ToolResult:
        return result

    def on_llm_error(self, ctx: RunContext, exc: Exception) -> bool:
        """返回 True 表示错误已自愈处理，引擎应立刻重试本次 LLM 调用。"""
        return False

    def after_turn(self, ctx: RunContext, status: str, final_reply: str) -> None:
        return None


_PLAN_ANCHOR_HEADER = "### 当前活跃执行计划（自动锚定）"


def _format_plan_anchor(plan: Any) -> str:
    """将 ctx.metadata['plan'] 格式化为紧凑计划锚点，防止摘要压缩后丢失任务进度。"""
    if not isinstance(plan, list) or not plan:
        return ""
    icons = {"pending": "[ ]", "in_progress": "[>]", "done": "[x]", "skipped": "[-]"}
    lines = [_PLAN_ANCHOR_HEADER]
    for item in plan:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "pending")
        icon = icons.get(status, "[ ]")
        item_id = str(item.get("id") or "?")
        title = str(item.get("title") or "").strip()
        if title:
            lines.append(f"- {icon} ({item_id}) {title} [{status}]")
    return "\n".join(lines) if len(lines) > 1 else ""


def _strip_existing_plan_anchor(text: str) -> str:
    idx = text.find(_PLAN_ANCHOR_HEADER)
    if idx == -1:
        return text.rstrip()
    return text[:idx].rstrip()


class ContextCompactionMiddleware(RuntimeMiddleware):
    """将 Working Memory 三级压缩、真实 Token 追踪与上下文超长自愈接入 Runtime。"""

    def __init__(self, memory: MemoryService) -> None:
        self.memory = memory
        self._compacted_on_overflow_step: int = -1

    def before_turn(self, ctx: RunContext, user_input: str) -> None:
        self._compacted_on_overflow_step = -1

    def _anchor_plan_after_compaction(self, ctx: RunContext, report: Any) -> None:
        """在 summary/emergency 压缩后将当前计划锚定进摘要与上下文，防止长程任务漂移。"""
        if report.level not in ("summary", "emergency"):
            return
        anchor = _format_plan_anchor(ctx.metadata.get("plan"))
        if not anchor:
            return

        # 同步更新内存中的 _current_summary（去重覆盖旧锚点）
        if hasattr(self.memory, "context"):
            base_summary = _strip_existing_plan_anchor(
                getattr(self.memory.context, "_current_summary", "") or ""
            )
            self.memory.context._current_summary = (
                f"{base_summary}\n\n{anchor}" if base_summary else anchor
            )

        # 优先附加到摘要节点消息中；若紧急截断时无摘要节点，则紧随 system 后插入锚点对
        for msg in ctx.messages:
            content = msg.get("content")
            if msg.get("role") == "user" and isinstance(content, str) and "[系统自动提示:" in content:
                cleaned = _strip_existing_plan_anchor(content)
                msg["content"] = f"{cleaned}\n\n{anchor}"
                return

        # 若紧急截断时无摘要节点，仅在剩余预算充足时才插入独立锚点对，防止二次突破 max_context_tokens
        anchor_pair = [
            {
                "role": "user",
                "content": f"[系统自动提示: 压缩后为您保留当前执行计划进度，请继续按计划推进]\n\n{anchor}",
            },
            {
                "role": "assistant",
                "content": "[系统自动回复: 收到，已牢记当前计划进度并继续执行。]",
            },
        ]
        if hasattr(self.memory, "context"):
            projected = self.memory.context.estimate_tokens(ctx.messages + anchor_pair)
            if projected > self.memory.context.max_context_tokens:
                return

        insert_pos = 1 if ctx.messages and ctx.messages[0].get("role") == "system" else 0
        ctx.messages[insert_pos:insert_pos] = anchor_pair

    def _maybe_save_checkpoint(self, ctx: RunContext, report: Any) -> None:
        if report.level not in ("summary", "emergency"):
            return
        try:
            summary = getattr(self.memory.context, "_current_summary", "") or ""
            last_msg_id = self.memory.history_store.get_max_message_id(ctx.session_id)
            snapshot_json = json.dumps(ctx.messages, ensure_ascii=False)
            self.memory.history_store.save_checkpoint(
                ctx.session_id,
                summary=summary,
                last_message_id=last_msg_id,
                messages_json=snapshot_json,
            )
        except Exception:  # noqa: BLE001 — checkpoint 写入失败不阻塞主流程
            return

    def before_llm_call(self, ctx: RunContext) -> Optional[str]:
        ctx.messages, report = self.memory.ensure_within_budget(ctx.messages)
        if report.level in ("micro", "summary", "emergency"):
            self._anchor_plan_after_compaction(ctx, report)
            self._maybe_save_checkpoint(ctx, report)
            ctx.emit(
                ContextCompacted(
                    level=report.level,  # type: ignore[arg-type]
                    tokens_before=report.tokens_before,
                    tokens_after=report.tokens_after,
                    archived_tool_count=report.archived_tool_count,
                    summary_round=report.summary_round,
                )
            )
        return None

    def after_llm_call(self, ctx: RunContext, response: Any) -> None:
        usage = getattr(response, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", None) if usage is not None else None
        if isinstance(prompt_tokens, int) and prompt_tokens > 0:
            self.memory.update_token_usage(prompt_tokens, len(ctx.messages))

    def on_llm_error(self, ctx: RunContext, exc: Exception) -> bool:
        if is_context_length_error(exc) and self._compacted_on_overflow_step != ctx.step:
            self._compacted_on_overflow_step = ctx.step
            ctx.messages, report = self.memory.ensure_within_budget(
                ctx.messages, force_summary=True
            )
            if report.level in ("micro", "summary", "emergency"):
                self._anchor_plan_after_compaction(ctx, report)
                self._maybe_save_checkpoint(ctx, report)
                ctx.emit(
                    ContextCompacted(
                        level=report.level,  # type: ignore[arg-type]
                        tokens_before=report.tokens_before,
                        tokens_after=report.tokens_after,
                        archived_tool_count=report.archived_tool_count,
                        summary_round=report.summary_round,
                    )
                )
            return True
        return False


class BudgetAndDoomLoopMiddleware(RuntimeMiddleware):
    """四维运行预算守卫 + 基于结构化 ToolResult.ok 的死循环两级干预/熔断。"""

    def __init__(self, window_size: int = 6) -> None:
        self._window_size = max(3, window_size)
        self._consecutive_tool_errors: int = 0
        self._recent_failed_sigs: deque[tuple[str, str]] = deque(maxlen=self._window_size)

    def before_turn(self, ctx: RunContext, user_input: str) -> None:
        self._consecutive_tool_errors = 0
        self._recent_failed_sigs = deque(maxlen=self._window_size)

    def before_llm_call(self, ctx: RunContext) -> Optional[str]:
        elapsed = time.monotonic() - ctx.started_at
        if elapsed > ctx.budget.max_wall_seconds:
            ctx.metadata["abort_status"] = "budget_exceeded"
            return (
                f"已超过单轮最大运行耗时预算（{ctx.budget.max_wall_seconds:.0f}s），"
                "已安全中止当前任务。"
            )

        if ctx.total_tokens >= ctx.budget.max_total_tokens:
            ctx.metadata["abort_status"] = "budget_exceeded"
            return (
                f"已达到单轮累计 Token 预算上限（{ctx.budget.max_total_tokens}），"
                "已安全中止当前任务。"
            )
        return None

    def after_tool_call(
        self, ctx: RunContext, req: ToolCallRequest, result: ToolResult
    ) -> ToolResult:
        # 仅人工交互主动拒绝（user_denied）或中断取消（cancelled）不计入死循环报错；
        # 策略硬拦截（policy_denied，如 DONT_ASK 模式）与 OS 权限报错必须计入死循环，防止原地重试烧光步数
        if result.error_code in ("user_denied", "cancelled"):
            return result

        if not result.ok:
            self._consecutive_tool_errors += 1
            sig = normalize_tool_signature(req.tool_name, req.raw_args)
            self._recent_failed_sigs.append(sig)
            repeat_count = sum(1 for s in self._recent_failed_sigs if s == sig)

            if repeat_count == 2:
                guided_output = (
                    f"{result.output}\n"
                    "[Runtime 提示] 近期已第 2 次以相同参数调用此工具并失败，"
                    "请停止盲目重试，先分析根因或改用其他方案。"
                )
                result = ToolResult(
                    ok=False,
                    output=guided_output,
                    error_code=result.error_code,
                )
            elif repeat_count >= 3:
                ctx.metadata["abort_status"] = "doom_loop"
                ctx.metadata["abort_reason"] = (
                    f"检测到死循环：工具 '{req.tool_name}' 近期已第 3 次以相同参数调用失败，"
                    "已熔断中止当前任务。"
                )

            if (
                "abort_reason" not in ctx.metadata
                and self._consecutive_tool_errors >= ctx.budget.max_consecutive_tool_errors
            ):
                ctx.metadata["abort_status"] = "doom_loop"
                ctx.metadata["abort_reason"] = (
                    f"连续工具调用失败已达上限（{ctx.budget.max_consecutive_tool_errors} 次），"
                    "已安全熔断，请检查错误详情后重试。"
                )
        else:
            self._consecutive_tool_errors = 0

        return result


class PermissionMiddleware(RuntimeMiddleware):
    """在工具执行前应用 PermissionPolicy 分级权限判定与 HITL 审批。"""

    def __init__(self, policy: PermissionPolicy) -> None:
        self.policy = policy

    def before_tool_call(
        self, ctx: RunContext, req: ToolCallRequest, tool: Tool
    ) -> ToolDecision:
        return self.policy.evaluate(ctx, req, tool)


class PersistenceMiddleware(RuntimeMiddleware):
    """统一将对话与工具调用持久化到 HistoryStore 并触发向量嵌入。"""

    def __init__(self, memory: MemoryService) -> None:
        self.memory = memory

    def before_turn(self, ctx: RunContext, user_input: str) -> None:
        self.memory.history_store.upsert_session(
            ctx.session_id,
            title=user_input[:40],
            model=getattr(self.memory, "model_name", ""),
        )
        msg_id = self.memory.history_store.insert(ctx.session_id, "user", user_input)
        self.memory.embed_message(msg_id, "user", user_input)

    def after_llm_call(self, ctx: RunContext, response: Any) -> None:
        choices = getattr(response, "choices", None) or []
        if not choices:
            return
        choice = choices[0]
        tool_calls = getattr(choice.message, "tool_calls", None)
        # 与 AgentRuntime.run_turn 保持完全一致：仅当真正要进入工具批次执行时才落库 tool_calls
        if tool_calls and getattr(choice, "finish_reason", None) != "stop":
            assistant_msg = choice.message.model_dump()
            self.memory.history_store.insert(
                ctx.session_id,
                "assistant",
                assistant_msg.get("content") or "",
                tool_calls_json=json.dumps(
                    assistant_msg.get("tool_calls") or [],
                    ensure_ascii=False,
                ),
            )

    def after_tool_call(
        self, ctx: RunContext, req: ToolCallRequest, result: ToolResult
    ) -> ToolResult:
        msg_id = self.memory.history_store.insert(
            ctx.session_id,
            "tool",
            result.output,
            tool_name=req.tool_name,
            tool_call_id=req.call_id,
        )
        self.memory.embed_message(msg_id, "tool", result.output)
        return result

    def after_turn(self, ctx: RunContext, status: str, final_reply: str) -> None:
        if status == "error":
            return
        msg_id = self.memory.history_store.insert(
            ctx.session_id, "assistant", final_reply
        )
        self.memory.embed_message(msg_id, "assistant", final_reply)
