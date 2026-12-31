from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from react_agent.runtime.context import RunContext
from react_agent.runtime.events import PlanItem, PlanUpdated
from react_agent.tools.tools import Tool, ToolResult, ToolRiskLevel


class PlanItemInput(BaseModel):
    """单条任务计划步骤"""

    id: str = Field(..., min_length=1, description="步骤唯一标识（如 '1'、'step_a'）")
    title: str = Field(..., min_length=1, description="简短明确的步骤描述")
    status: Literal["pending", "in_progress", "done", "skipped"] = Field(
        ...,
        description="步骤状态：pending | in_progress | done | skipped（同一时刻最多 1 条为 in_progress）",
    )


class UpdatePlanParams(BaseModel):
    """更新任务执行计划的参数"""

    items: list[PlanItemInput] = Field(
        ...,
        min_length=1,
        description="完整的有序任务清单（每次调用全量覆盖旧清单）",
    )


class UpdatePlan(Tool):
    """结构化任务计划工具（EP10 Planning）：显式维护待办清单与单步推进约束。"""

    name = "update_plan"
    description = (
        "创建或更新当前任务的结构化执行计划（Todo List）。\n"
        "适用场景：处理 3 步以上复杂任务或排障流程前，先列出清晰步骤并随进展同步更新状态。\n"
        "硬约束：同一时间最多只能有 1 个步骤处于 in_progress 状态。"
    )
    params_model = UpdatePlanParams
    # 仅修改内存上下文中的计划清单，无磁盘/外部副作用，可在 strict 与 dont_ask 模式下安全自动放行
    risk_level = ToolRiskLevel.READ_ONLY
    concurrent_safe = False

    def __init__(self, ctx: RunContext) -> None:
        self.ctx = ctx

    def execute_result(self, items: list[dict] | list[PlanItemInput]) -> ToolResult:
        normalized: list[PlanItem] = []
        seen_ids: set[str] = set()
        in_progress_count = 0

        for raw in items:
            if isinstance(raw, PlanItemInput):
                item_id = raw.id.strip()
                title = raw.title.strip()
                status = raw.status
            else:
                item_id = str(raw.get("id", "")).strip()
                title = str(raw.get("title", "")).strip()
                status = raw.get("status", "pending")

            if not item_id or not title:
                return ToolResult(
                    ok=False,
                    output="错误：计划条目的 id 与 title 均不能为空。",
                    error_code="invalid_plan_item",
                )
            if item_id in seen_ids:
                return ToolResult(
                    ok=False,
                    output=f"错误：计划条目 id 重复（'{item_id}'），请保证每条 id 唯一。",
                    error_code="duplicate_plan_id",
                )
            seen_ids.add(item_id)

            if status == "in_progress":
                in_progress_count += 1
            normalized.append(PlanItem(id=item_id, title=title, status=status))

        if in_progress_count > 1:
            return ToolResult(
                ok=False,
                output=(
                    f"错误：同一时刻最多只允许 1 项为 in_progress（当前提交了 {in_progress_count} 项），"
                    "请修正后再提交。"
                ),
                error_code="multiple_in_progress",
            )

        self.ctx.metadata["plan"] = [
            {"id": it.id, "title": it.title, "status": it.status}
            for it in normalized
        ]
        self.ctx.emit(PlanUpdated(step=self.ctx.step, items=tuple(normalized)))

        icon_map = {
            "pending": "[ ]",
            "in_progress": "[>]",
            "done": "[x]",
            "skipped": "[-]",
        }
        lines = ["当前计划已更新："]
        for it in normalized:
            lines.append(f"{icon_map[it.status]} ({it.id}) {it.title} [{it.status}]")
        return ToolResult(ok=True, output="\n".join(lines))

    def execute(self, items: list[dict] | list[PlanItemInput]) -> str:
        return self.execute_result(items=items).output
