from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Optional, Union

from openai import OpenAI
from pydantic import BaseModel, Field

from react_agent.runtime.context import RunBudget, RunContext
from react_agent.runtime.engine import AgentRuntime
from react_agent.runtime.events import TurnFinished
from react_agent.runtime.middleware import BudgetAndDoomLoopMiddleware, RuntimeMiddleware
from react_agent.runtime.observability import ToolOutputSpilloverMiddleware, TraceLoggingMiddleware
from react_agent.tools.file_guard import FileGuard
from react_agent.tools.tools import ReadFile, Tool, ToolResult, ToolRiskLevel

if TYPE_CHECKING:
    from react_agent.skills.loader import SkillLoader


# ── LoadSkill 工具 ──────────────────────────────────────────────


class LoadSkillParams(BaseModel):
    """按需加载领域技能 SOP 的参数"""

    name: str = Field(..., description="技能名称（来自系统提示中的 Skills 列表），例如 'safe-refactor'")


class LoadSkill(Tool):
    """按需加载 skills/<name>/SKILL.md 中的领域 SOP，避免常驻占用上下文。"""

    name = "load_skill"
    description = (
        "按需读取指定领域技能（SKILL.md）的完整操作规范（SOP）。\n"
        "当任务匹配系统提示中列出的某个 Skill 时，先调用此工具获取标准流程后再动手。"
    )
    params_model = LoadSkillParams
    risk_level = ToolRiskLevel.READ_ONLY
    concurrent_safe = True

    def __init__(self, loader: SkillLoader) -> None:
        self.loader = loader

    def execute_result(self, name: str) -> ToolResult:
        try:
            content = self.loader.load_skill(name)
        except ValueError as exc:
            return ToolResult(ok=False, output=f"错误：{exc}", error_code="invalid_skill")
        except KeyError as exc:
            return ToolResult(ok=False, output=f"错误：{exc.args[0]}", error_code="not_found")
        return ToolResult(ok=True, output=content)

    def execute(self, name: str) -> str:
        return self.execute_result(name).output


# ── DelegateExplore 只读探索子 Agent 工具 ────────────────────────


_EXPLORE_SYSTEM_PROMPT = (
    "你是一个只读代码库与资料探索子 Agent（ExploreSubagent）。\n"
    "你的职责：\n"
    "1. 仅使用只读工具（如 read_file、search_history、read_memory_topic、load_skill）搜集事实；\n"
    "2. 严禁假设未读取过的文件内容，结论必须附带具体文件路径、符号名或关键证据；\n"
    "3. 完成调研后输出精简、结构化的结论给主 Agent，不要输出冗长客套话。"
)


class DelegateExploreParams(BaseModel):
    """委派只读探索子 Agent 的参数"""

    task: str = Field(
        ...,
        description="明确、具体的只读调研任务描述（例如：找出所有引用 HistoryStore 的位置并总结其调用方式）",
    )
    max_steps: int = Field(
        default=8,
        ge=1,
        le=15,
        description="子 Agent 最大推理步数（默认 8，上限 15）",
    )


# 子 Agent 禁止继承的工具名：防递归派生（delegate_explore）与防工作线程篡改父级计划（update_plan）
_EXCLUDED_SUBAGENT_TOOLS: frozenset[str] = frozenset({"delegate_explore", "update_plan"})


class DelegateExplore(Tool):
    """将多步只读调研任务委派给隔离的 ExploreSubagent，只返回精简结论，不污染主上下文。"""

    name = "delegate_explore"
    description = (
        "派生一个隔离的只读探索子 Agent（ExploreSubagent）去阅读多个文件、检索历史或梳理模块关系，"
        "最终只向主上下文返回精简结论。\n"
        "适用场景：需要大量只读调研但不想让中间文件内容撑爆主对话窗口时。"
    )
    params_model = DelegateExploreParams
    risk_level = ToolRiskLevel.READ_ONLY
    concurrent_safe = True

    def __init__(
        self,
        parent_ctx: RunContext,
        client: OpenAI,
        model_name: str,
        *,
        max_total_tokens: int = 40_000,
        max_wall_seconds: float = 120.0,
        max_output_chars: int = 4000,
        llm_max_retries: int = 2,
        retry_base_delay: float = 1.0,
        spillover_dir: Optional[Union[str, Path]] = None,
        spillover_max_chars: int = 6000,
        trace_dir: Optional[Union[str, Path]] = None,
    ) -> None:
        self.parent_ctx = parent_ctx
        self.client = client
        self.model_name = model_name
        self.max_total_tokens = max(1000, max_total_tokens)
        self.max_wall_seconds = max(5.0, max_wall_seconds)
        self.max_output_chars = max(400, max_output_chars)
        self.llm_max_retries = max(0, llm_max_retries)
        self.retry_base_delay = max(0.0, retry_base_delay)
        self.spillover_dir = spillover_dir
        self.spillover_max_chars = max(500, spillover_max_chars)
        self.trace_dir = trace_dir

    def _select_readonly_tools(self) -> dict[str, Tool]:
        """仅继承父上下文的只读工具：防递归、排除 update_plan，并为 ReadFile 克隆独立 FileGuard 隔离 seen_hashes。"""
        selected: dict[str, Tool] = {}
        for name, tool in self.parent_ctx.tools.items():
            if (
                tool.risk_level != ToolRiskLevel.READ_ONLY
                or name == self.name
                or name in _EXCLUDED_SUBAGENT_TOOLS
            ):
                continue
            if isinstance(tool, ReadFile):
                isolated_guard = FileGuard(
                    workspace_root=tool.guard.workspace_root,
                    extra_readonly_roots=tool.guard.extra_readonly_roots,
                    block_sensitive_files=tool.guard.block_sensitive_files,
                )
                selected[name] = ReadFile(isolated_guard)
            else:
                selected[name] = tool
        return selected

    def execute_result(self, task: str, max_steps: int = 8) -> ToolResult:
        cleaned_task = task.strip()
        if not cleaned_task:
            return ToolResult(ok=False, output="错误：探索任务描述不能为空。", error_code="invalid_args")

        if self.parent_ctx.cancel_token.is_cancelled:
            return ToolResult(
                ok=False,
                output="[已中断：父任务已取消，探索子 Agent 未启动]",
                error_code="cancelled",
            )

        readonly_tools = self._select_readonly_tools()
        sub_budget = RunBudget(
            max_steps=max(1, min(15, max_steps)),
            max_total_tokens=self.max_total_tokens,
            max_wall_seconds=self.max_wall_seconds,
            max_consecutive_tool_errors=3,
        )
        sub_ctx = self.parent_ctx.fork(
            session_id=f"{self.parent_ctx.session_id}:explore:{uuid.uuid4().hex[:8]}",
            system_prompt=_EXPLORE_SYSTEM_PROMPT,
            tools=readonly_tools,
            budget=sub_budget,
        )

        sub_middlewares: list[RuntimeMiddleware] = [BudgetAndDoomLoopMiddleware()]
        if self.spillover_dir is not None:
            sub_middlewares.append(
                ToolOutputSpilloverMiddleware(
                    spillover_dir=self.spillover_dir,
                    max_chars=self.spillover_max_chars,
                )
            )
        if self.trace_dir is not None:
            sub_middlewares.append(
                TraceLoggingMiddleware(
                    trace_dir=self.trace_dir,
                    model_name=self.model_name,
                )
            )

        sub_runtime = AgentRuntime(
            client=self.client,
            model_name=self.model_name,
            middlewares=sub_middlewares,
            llm_max_retries=self.llm_max_retries,
            retry_base_delay=self.retry_base_delay,
            stream_llm=False,
        )

        finished: Optional[TurnFinished] = None
        for event in sub_runtime.run_turn(sub_ctx, cleaned_task):
            if isinstance(event, TurnFinished):
                finished = event

        # 线程安全地将子 Agent 真实消耗的 Token 汇总回父上下文，确保并发子 Agent 不丢账
        self.parent_ctx.add_token_usage(
            sub_ctx.total_prompt_tokens,
            sub_ctx.total_completion_tokens,
        )

        if finished is None:
            return ToolResult(
                ok=False,
                output="错误：ExploreSubagent 未正常结束。",
                error_code="subagent_failed",
            )

        reply = finished.final_reply or "(无输出)"
        if len(reply) > self.max_output_chars:
            reply = (
                f"{reply[:self.max_output_chars]}\n"
                f"... [探索结论已截断，原长 {len(reply)} 字符]"
            )

        header = (
            f"[ExploreSubagent model={self.model_name}, status={finished.status}, "
            f"steps={finished.steps}, tokens={finished.total_prompt_tokens + finished.total_completion_tokens}]"
        )
        output = f"{header}\n{reply}"
        ok = finished.status == "completed"
        error_code = None if ok else f"subagent_{finished.status}"
        return ToolResult(ok=ok, output=output, error_code=error_code)

    def execute(self, task: str, max_steps: int = 8) -> str:
        return self.execute_result(task, max_steps=max_steps).output
