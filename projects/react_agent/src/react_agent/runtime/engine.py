from __future__ import annotations

import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from typing import Any, Iterator, Literal, Optional

from openai import OpenAI

from react_agent.runtime.context import (
    RunCancelledError,
    RunContext,
    ToolCallRequest,
    TurnState,
)
from react_agent.runtime.events import (
    LLMRetryScheduled,
    RuntimeEvent,
    StepStarted,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
    TurnFinished,
    TurnStarted,
)
from react_agent.runtime.middleware import RuntimeMiddleware
from react_agent.runtime.retry import call_llm_with_retry, is_transient_llm_error
from react_agent.tools.tools import Tool, ToolResult


def _parse_args_safe(raw_args: str) -> dict[str, Any]:
    """容错解析工具参数 JSON，供事件展示与权限策略检查。"""
    if not raw_args or not raw_args.strip():
        return {}
    try:
        parsed = json.loads(raw_args)
        return parsed if isinstance(parsed, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def _preview_output(text: str, max_chars: int = 160) -> str:
    compact = " ".join(text.splitlines()).strip()
    if len(compact) <= max_chars:
        return compact
    return compact[:max_chars] + "..."


class _AssembledMessage:
    """将流式 delta 拼装结果包装为兼容 OpenAI SDK message 的对象。"""

    def __init__(self, content: Optional[str], tool_calls: Optional[list[Any]]) -> None:
        self.role = "assistant"
        self.content = content
        self.tool_calls = tool_calls

    def model_dump(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "role": "assistant",
            "content": self.content,
        }
        if self.tool_calls:
            payload["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": getattr(tc, "type", "function"),
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in self.tool_calls
            ]
        return payload


class AgentRuntime:
    """事件驱动的 ReAct 执行引擎：状态机 + Middleware 管道 + 读写分离并发调度 + 流式输出 + 优雅中断。"""

    def __init__(
        self,
        client: OpenAI,
        model_name: str,
        middlewares: Optional[list[RuntimeMiddleware]] = None,
        llm_max_retries: int = 3,
        retry_base_delay: float = 1.0,
        max_tool_workers: int = 4,
        stream_llm: bool = False,
    ) -> None:
        self.client = client
        self.model_name = model_name
        self.middlewares: list[RuntimeMiddleware] = list(middlewares or [])
        self.llm_max_retries = max(0, llm_max_retries)
        self.retry_base_delay = max(0.0, retry_base_delay)
        self.max_tool_workers = max(1, max_tool_workers)
        self.stream_llm = stream_llm

    def _build_llm_kwargs(self, ctx: RunContext, *, stream: bool = False) -> dict[str, Any]:
        """构造 OpenAI chat.completions.create 参数：无可用工具时省略 tools，避免真实 API 报 400。"""
        kwargs: dict[str, Any] = {
            "model": self.model_name,
            "messages": ctx.messages,
        }
        schemas = ctx.tool_schemas()
        if schemas:
            kwargs["tools"] = schemas
        if stream:
            kwargs["stream"] = True
            kwargs["stream_options"] = {"include_usage": True}
        return kwargs

    def _invoke_llm_stream(
        self, ctx: RunContext
    ) -> Iterator[tuple[Optional[TextDelta], Optional[Any]]]:
        """流式调用 LLM，边推送 TextDelta 边拼装 tool_calls 与 usage，支持中断、连接关闭与重试。"""
        attempt = 0
        while True:
            if ctx.cancel_token.is_cancelled:
                raise RunCancelledError(ctx.cancel_token.reason or "用户中断")

            emitted_any = False
            try:
                stream = self.client.chat.completions.create(
                    **self._build_llm_kwargs(ctx, stream=True)
                )
                content_parts: list[str] = []
                tc_acc: dict[int, dict[str, str]] = {}
                finish_reason: Optional[str] = None
                usage: Any = None

                try:
                    for chunk in stream:
                        if ctx.cancel_token.is_cancelled:
                            raise RunCancelledError(ctx.cancel_token.reason or "用户中断")

                        chunk_usage = getattr(chunk, "usage", None)
                        if chunk_usage is not None:
                            usage = chunk_usage

                        choices = getattr(chunk, "choices", None) or []
                        if not choices:
                            continue
                        choice = choices[0]
                        if getattr(choice, "finish_reason", None):
                            finish_reason = choice.finish_reason

                        delta = getattr(choice, "delta", None)
                        if delta is None:
                            continue

                        delta_content = getattr(delta, "content", None)
                        if delta_content:
                            emitted_any = True
                            content_parts.append(delta_content)
                            yield (TextDelta(step=ctx.step, delta=delta_content), None)

                        delta_tool_calls = getattr(delta, "tool_calls", None) or []
                        for dtc in delta_tool_calls:
                            idx = int(getattr(dtc, "index", 0) or 0)
                            entry = tc_acc.setdefault(
                                idx,
                                {"id": "", "type": "function", "name": "", "arguments": ""},
                            )
                            if getattr(dtc, "id", None):
                                entry["id"] += str(dtc.id)
                            if getattr(dtc, "type", None):
                                entry["type"] = str(dtc.type)
                            fn = getattr(dtc, "function", None)
                            if fn is not None:
                                if getattr(fn, "name", None):
                                    entry["name"] += str(fn.name)
                                if getattr(fn, "arguments", None):
                                    entry["arguments"] += str(fn.arguments)
                finally:
                    close_fn = getattr(stream, "close", None)
                    if callable(close_fn):
                        try:
                            close_fn()
                        except Exception:  # noqa: BLE001 — 流关闭异常不覆盖原始异常
                            pass

                assembled_tcs: Optional[list[Any]] = None
                if tc_acc:
                    assembled_tcs = [
                        SimpleNamespace(
                            id=entry["id"],
                            type=entry["type"] or "function",
                            function=SimpleNamespace(
                                name=entry["name"],
                                arguments=entry["arguments"],
                            ),
                        )
                        for _, entry in sorted(tc_acc.items(), key=lambda kv: kv[0])
                    ]

                full_content = "".join(content_parts) if content_parts else None
                message = _AssembledMessage(content=full_content, tool_calls=assembled_tcs)
                response = SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            finish_reason=finish_reason or ("tool_calls" if assembled_tcs else "stop"),
                            message=message,
                        )
                    ],
                    usage=usage,
                )
                yield (None, response)
                return
            except RunCancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 — 流式调用错误分类处理
                if not emitted_any and self._handle_llm_error(ctx, exc):
                    continue
                if not emitted_any and is_transient_llm_error(exc) and attempt < self.llm_max_retries:
                    attempt += 1
                    delay = self.retry_base_delay * (2 ** (attempt - 1))
                    if delay > 0:
                        delay += random.uniform(0.0, min(0.3, delay * 0.25))
                    ctx.emit(
                        LLMRetryScheduled(
                            attempt=attempt,
                            max_retries=self.llm_max_retries,
                            delay_seconds=delay,
                            error_type=type(exc).__name__,
                        )
                    )
                    if delay > 0 and ctx.cancel_token.wait(delay):
                        raise RunCancelledError(ctx.cancel_token.reason or "用户中断") from exc
                    continue
                raise

    def _finish_turn(
        self,
        ctx: RunContext,
        status: Literal["completed", "interrupted", "budget_exceeded", "doom_loop", "error"],
        final_reply: str,
        *,
        append_assistant_msg: bool = True,
    ) -> Iterator[RuntimeEvent]:
        state_map = {
            "completed": TurnState.COMPLETED,
            "interrupted": TurnState.INTERRUPTED,
            "budget_exceeded": TurnState.ABORTED,
            "doom_loop": TurnState.ABORTED,
            "error": TurnState.FAILED,
        }
        ctx.state = state_map[status]
        if append_assistant_msg:
            ctx.messages.append({"role": "assistant", "content": final_reply})
        for mw in self.middlewares:
            mw.after_turn(ctx, status, final_reply)
        for ev in ctx.drain_events():
            yield ev
        yield TurnFinished(
            status=status,
            final_reply=final_reply,
            steps=ctx.step,
            total_prompt_tokens=ctx.total_prompt_tokens,
            total_completion_tokens=ctx.total_completion_tokens,
        )

    def _handle_llm_error(self, ctx: RunContext, exc: Exception) -> bool:
        for mw in self.middlewares:
            if mw.on_llm_error(ctx, exc):
                return True
        return False

    def _execute_tool_batch(
        self,
        ctx: RunContext,
        raw_tool_calls: list[Any],
    ) -> Iterator[RuntimeEvent]:
        """执行一批 tool_calls：串行权限审批 → 只读并发/写操作串行 → 保序回填与中断配对保护。"""
        requests: list[ToolCallRequest] = [
            ToolCallRequest(
                step=ctx.step,
                call_id=tc.id,
                tool_name=tc.function.name,
                raw_args=tc.function.arguments or "",
                parsed_args=_parse_args_safe(tc.function.arguments or ""),
            )
            for tc in raw_tool_calls
        ]

        # 阶段 1：串行权限审批与前置拦截（避免并发弹窗冲突）
        ctx.state = TurnState.TOOL_APPROVAL
        pre_results: dict[str, tuple[ToolResult, int]] = {}
        approved: list[tuple[ToolCallRequest, Tool]] = []
        appended_ids: set[str] = set()

        try:
            for req in requests:
                if ctx.cancel_token.is_cancelled:
                    pre_results[req.call_id] = (
                        ToolResult(
                            ok=False,
                            output="[已中断：操作已被用户取消，未执行]",
                            error_code="cancelled",
                        ),
                        0,
                    )
                    continue

                tool = ctx.tools.get(req.tool_name)
                if tool is None:
                    pre_results[req.call_id] = (
                        ToolResult(
                            ok=False,
                            output=f"错误：未知工具 {req.tool_name}",
                            error_code="unknown_tool",
                        ),
                        0,
                    )
                    continue

                denied_reason: Optional[str] = None
                denied_error_code: str = "policy_denied"
                for mw in self.middlewares:
                    decision = mw.before_tool_call(ctx, req, tool)
                    for ev in ctx.drain_events():
                        yield ev
                    if not decision.allow:
                        denied_reason = decision.reason or f"工具 '{req.tool_name}' 被策略拒绝。"
                        denied_error_code = decision.error_code or "policy_denied"
                        break

                if denied_reason is not None:
                    pre_results[req.call_id] = (
                        ToolResult(
                            ok=False,
                            output=denied_reason,
                            error_code=denied_error_code,
                        ),
                        0,
                    )
                else:
                    approved.append((req, tool))

            # 阶段 2：读写分离调度（全批只读且 >= 2 时并发，否则串行）
            ctx.state = TurnState.TOOL_EXECUTING
            can_run_concurrent = len(approved) >= 2 and all(
                tool.concurrent_safe for _, tool in approved
            )

            if can_run_concurrent:
                for req, _ in approved:
                    yield ToolCallStarted(
                        step=req.step,
                        call_id=req.call_id,
                        tool_name=req.tool_name,
                        arguments=dict(req.parsed_args),
                    )

                def _run_one(item: tuple[ToolCallRequest, Tool]) -> tuple[ToolResult, int]:
                    req, tool = item
                    if ctx.cancel_token.is_cancelled:
                        return (
                            ToolResult(
                                ok=False,
                                output="[已中断：操作已被用户取消，未执行]",
                                error_code="cancelled",
                            ),
                            0,
                        )
                    t0 = time.monotonic()
                    res = tool.safe_execute_result(req.raw_args)
                    return res, int((time.monotonic() - t0) * 1000)

                workers = min(self.max_tool_workers, len(approved))
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    futures = [pool.submit(_run_one, item) for item in approved]
                    for (req, _), fut in zip(approved, futures):
                        pre_results[req.call_id] = fut.result()
            else:
                for req, tool in approved:
                    if ctx.cancel_token.is_cancelled:
                        pre_results[req.call_id] = (
                            ToolResult(
                                ok=False,
                                output="[已中断：操作已被用户取消，未执行]",
                                error_code="cancelled",
                            ),
                            0,
                        )
                        continue

                    yield ToolCallStarted(
                        step=req.step,
                        call_id=req.call_id,
                        tool_name=req.tool_name,
                        arguments=dict(req.parsed_args),
                    )
                    t0 = time.monotonic()
                    res = tool.safe_execute_result(req.raw_args)
                    duration_ms = int((time.monotonic() - t0) * 1000)
                    pre_results[req.call_id] = (res, duration_ms)

            # 阶段 3：严格按原始 tool_calls 顺序运行 after_tool_call、回填 messages 并发射事件
            for req in requests:
                result, duration_ms = pre_results[req.call_id]
                for mw in self.middlewares:
                    result = mw.after_tool_call(ctx, req, result)
                    for ev in ctx.drain_events():
                        yield ev

                ctx.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": req.call_id,
                        "content": result.output,
                    }
                )
                appended_ids.add(req.call_id)
                yield ToolCallFinished(
                    step=req.step,
                    call_id=req.call_id,
                    tool_name=req.tool_name,
                    ok=result.ok,
                    duration_ms=duration_ms,
                    output_preview=_preview_output(result.output),
                )
        finally:
            # 异常或外部提前关闭生成器时，强行补齐尚未回填的 tool_call_id，守住 OpenAI 协议配对不变量
            for req in requests:
                if req.call_id not in appended_ids:
                    fallback_out = (
                        pre_results[req.call_id][0].output
                        if req.call_id in pre_results
                        else "[系统保护：工具批次执行中断，未记录返回结果]"
                    )
                    ctx.messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": req.call_id,
                            "content": fallback_out,
                        }
                    )
                    appended_ids.add(req.call_id)

    def run_turn(self, ctx: RunContext, user_input: str) -> Iterator[RuntimeEvent]:
        """执行单轮用户输入，以事件流形式推送全部状态变迁。"""
        ctx.reset_turn_counters()
        ctx.messages.append({"role": "user", "content": user_input})
        for mw in self.middlewares:
            mw.before_turn(ctx, user_input)
        yield TurnStarted(session_id=ctx.session_id, user_input=user_input)
        for ev in ctx.drain_events():
            yield ev

        for step in range(1, ctx.budget.max_steps + 1):
            ctx.step = step
            ctx.state = TurnState.PRE_STEP
            yield StepStarted(step=step, max_steps=ctx.budget.max_steps)

            if ctx.cancel_token.is_cancelled:
                yield from self._finish_turn(
                    ctx,
                    "interrupted",
                    f"当前任务已取消（{ctx.cancel_token.reason or '用户中断'}）。",
                )
                return

            # 执行 before_llm_call（预算检查 + 三级压缩漏斗）
            for mw in self.middlewares:
                abort_msg = mw.before_llm_call(ctx)
                for ev in ctx.drain_events():
                    yield ev
                if abort_msg:
                    status = ctx.metadata.get("abort_status", "budget_exceeded")
                    yield from self._finish_turn(ctx, status, abort_msg)
                    return

            # 调用 LLM（带瞬时重试、上下文超长自愈与取消感知）
            ctx.state = TurnState.LLM_CALLING

            def _on_retry(attempt: int, max_retries: int, delay: float, exc: Exception) -> None:
                ctx.emit(
                    LLMRetryScheduled(
                        attempt=attempt,
                        max_retries=max_retries,
                        delay_seconds=delay,
                        error_type=type(exc).__name__,
                    )
                )

            try:
                if self.stream_llm:
                    response = None
                    for delta_ev, assembled_resp in self._invoke_llm_stream(ctx):
                        for ev in ctx.drain_events():
                            yield ev
                        if delta_ev is not None:
                            yield delta_ev
                        if assembled_resp is not None:
                            response = assembled_resp
                else:
                    response = call_llm_with_retry(
                        lambda: self.client.chat.completions.create(
                            **self._build_llm_kwargs(ctx, stream=False)
                        ),
                        max_retries=self.llm_max_retries,
                        base_delay=self.retry_base_delay,
                        cancel_token=ctx.cancel_token,
                        on_retry_scheduled=_on_retry,
                        on_error=lambda exc: self._handle_llm_error(ctx, exc),
                    )
            except RunCancelledError:
                for ev in ctx.drain_events():
                    yield ev
                yield from self._finish_turn(
                    ctx,
                    "interrupted",
                    f"当前任务已取消（{ctx.cancel_token.reason or '用户中断'}）。",
                )
                return
            except Exception as exc:  # noqa: BLE001 — 不可恢复异常转为可读提示
                for ev in ctx.drain_events():
                    yield ev
                yield from self._finish_turn(
                    ctx,
                    "error",
                    f"错误：调用模型接口失败（{type(exc).__name__}: {exc}）",
                    append_assistant_msg=False,
                )
                return

            for ev in ctx.drain_events():
                yield ev

            # 统计用量并通知 after_llm_call 中间件
            usage = getattr(response, "usage", None)
            prompt_tokens = getattr(usage, "prompt_tokens", None) if usage is not None else None
            completion_tokens = getattr(usage, "completion_tokens", None) if usage is not None else None
            ctx.add_token_usage(
                prompt_tokens if isinstance(prompt_tokens, int) and prompt_tokens > 0 else 0,
                completion_tokens if isinstance(completion_tokens, int) and completion_tokens > 0 else 0,
            )

            choices = getattr(response, "choices", None) or []
            if not choices:
                yield from self._finish_turn(
                    ctx,
                    "error",
                    "错误：模型返回了空的 choices 列表，无法继续处理。",
                    append_assistant_msg=False,
                )
                return

            for mw in self.middlewares:
                mw.after_llm_call(ctx, response)
            for ev in ctx.drain_events():
                yield ev

            choice = choices[0]
            tool_calls = getattr(choice.message, "tool_calls", None)

            if choice.finish_reason == "stop" or not tool_calls:
                reply = choice.message.content or ""
                yield from self._finish_turn(ctx, "completed", reply)
                return

            # 存在 tool_calls：先追加 assistant 消息，再保证每个 tool_call_id 都有对应 tool 回复
            assistant_msg = choice.message.model_dump()
            ctx.messages.append(assistant_msg)

            yield from self._execute_tool_batch(ctx, list(tool_calls))

            if ctx.cancel_token.is_cancelled:
                yield from self._finish_turn(
                    ctx,
                    "interrupted",
                    f"当前任务已取消（{ctx.cancel_token.reason or '用户中断'}）。",
                )
                return

            abort_reason = ctx.metadata.get("abort_reason")
            if abort_reason:
                status = ctx.metadata.get("abort_status", "doom_loop")
                yield from self._finish_turn(ctx, status, abort_reason)
                return

        timeout_reply = (
            f"已达到单轮最大推理步数上限（{ctx.budget.max_steps} 步），已安全中止当前任务。"
        )
        yield from self._finish_turn(ctx, "budget_exceeded", timeout_reply)
