from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional, Union

from openai import OpenAI

from react_agent.config import (
    API_KEY,
    BASE_URL,
    COMPRESSION_MODEL,
    EMBED_BACKEND,
    EMBED_DIM,
    EMBED_MAX_TOKENS,
    EMBED_MODEL_ID,
    EMBED_TOOL_RESULTS,
    EMBED_TOP_K,
    HISTORY_DB_PATH,
    KEEP_RECENT_MESSAGES,
    MAX_CONTEXT_TOKENS,
    MEMORY_MD_PATH,
    MEMORY_TOPICS_DIR,
    MODEL_NAME,
    NEIGHBOR_WINDOW,
    RETRIEVAL_MODEL,
    RRF_K,
    SEARCH_TOP_K,
    USER_MD_PATH,
)
from react_agent.memory.history_store import (
    db_rows_to_openai_messages,
    repair_orphan_tool_calls,
)
from react_agent.memory.memory_manager import MemoryManager
from react_agent.runtime import (
    AgentRuntime,
    ApprovalHandler,
    BudgetAndDoomLoopMiddleware,
    CancellationToken,
    ContextCompactionMiddleware,
    PermissionMiddleware,
    PermissionMode,
    PermissionPolicy,
    PersistenceMiddleware,
    RunBudget,
    RunContext,
    RuntimeEvent,
    RuntimeMiddleware,
    ToolOutputSpilloverMiddleware,
    TraceLoggingMiddleware,
    TurnFinished,
)
from react_agent.tools.tools import Tool


class Agent:
    """对外门面类：组装 MemoryManager 与 AgentRuntime，保持向后兼容 API 并提供事件流入口。"""

    def __init__(
        self,
        tools,
        memory_manager=None,
        client: Optional[OpenAI] = None,
        max_iterations: int = 15,
        budget: Optional[RunBudget] = None,
        llm_max_retries: int = 3,
        retry_base_delay: float = 1.0,
        permission_mode: PermissionMode = PermissionMode.AUTO_EDIT,
        approval_handler: Optional[ApprovalHandler] = None,
        workspace_root: Optional[Union[str, Path]] = None,
        extra_middlewares: Optional[list[RuntimeMiddleware]] = None,
        max_tool_workers: int = 4,
        stream_llm: bool = False,
        trace_dir: Optional[Union[str, Path]] = None,
        spillover_dir: Optional[Union[str, Path]] = None,
        spillover_max_chars: int = 6000,
    ):
        self.client = client or OpenAI(api_key=API_KEY, base_url=BASE_URL)
        self.model_name = MODEL_NAME
        self.max_iterations = max(1, max_iterations)
        self.budget = budget or RunBudget(max_steps=self.max_iterations)
        self.llm_max_retries = max(0, llm_max_retries)
        self.retry_base_delay = max(0.0, retry_base_delay)

        # Memory 模块
        compression_model = COMPRESSION_MODEL or self.model_name
        self.memory = memory_manager or MemoryManager(
            client=self.client,
            model_name=compression_model,
            max_context_tokens=MAX_CONTEXT_TOKENS,
            keep_recent_messages=KEEP_RECENT_MESSAGES,
            history_db_path=HISTORY_DB_PATH,
            retrieval_model=RETRIEVAL_MODEL or self.model_name,
            search_top_k=SEARCH_TOP_K,
            neighbor_window=NEIGHBOR_WINDOW,
            embed_cfg={
                "backend": EMBED_BACKEND,
                "model_id": EMBED_MODEL_ID,
                "dim": EMBED_DIM,
                "max_tokens": EMBED_MAX_TOKENS,
            },
            embed_top_k=EMBED_TOP_K,
            rrf_k=RRF_K,
            embed_tool_results=EMBED_TOOL_RESULTS,
            user_md_path=USER_MD_PATH,
            memory_md_path=MEMORY_MD_PATH,
            topics_dir=MEMORY_TOPICS_DIR,
        )

        self.session_id = f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"

        # 基础 system prompt（长期记忆与 Skills 索引由 main.py 在 session 启动时注入，一个 session 中只注入一次）
        self._system_prompt = (
            "你是一个得力的 AI 助手。遵循 ReAct 工作流程。\n"
            "你可以使用工具来读写文件（read_file 支持 start_line/end_line 分段读取）、"
            "搜索文件与文本（优先使用只读安全的 glob_files 与 grep_search）、执行 bash 命令、"
            "按需检索历史对话（search_history）、"
            "管理长期记忆（manage_user_memory / read_memory_topic / write_memory_topic）、"
            "按需加载领域技能（load_skill）、维护任务计划（update_plan）、以及委派只读探索子 Agent（delegate_explore）。\n"
            "当用户提到之前做过的事、要求回忆过往讨论或引用当前上下文里没有的旧信息时，"
            "请主动调用 search_history 检索历史记录；平时无需调用。\n"
            "当任务匹配系统提示中列出的领域技能（Skills）时，请先调用 load_skill 读取完整 SOP。\n"
            "当任务需要 3 步以上推进时，可先调用 update_plan 制定有序清单并同步状态。\n"
            "当需要大量只读调研而不希望中间内容撑爆主上下文时，优先调用 delegate_explore。\n"
            "当你发现用户表达了偏好、使用了特定的技术栈或项目结构、"
            "或告知了值得跨会话保留的信息时，请主动调用 manage_user_memory 记录。"
        )

        tools_map: dict[str, Tool] = {tool.name: tool for tool in tools}
        self.ctx = RunContext(
            session_id=self.session_id,
            messages=[{"role": "system", "content": self._system_prompt}],
            tools=tools_map,
            budget=self.budget,
        )
        self.tool_schemas = self.ctx.tool_schemas()

        # 权限策略与中间件管道
        self.permission_policy = PermissionPolicy(
            mode=permission_mode,
            workspace_root=workspace_root,
            approval_handler=approval_handler,
        )
        middlewares: list[RuntimeMiddleware] = [
            BudgetAndDoomLoopMiddleware(),
            ContextCompactionMiddleware(self.memory),
            PermissionMiddleware(self.permission_policy),
        ]
        if spillover_dir is not None:
            middlewares.append(
                ToolOutputSpilloverMiddleware(
                    spillover_dir=spillover_dir,
                    max_chars=spillover_max_chars,
                )
            )
        middlewares.append(PersistenceMiddleware(self.memory))
        if trace_dir is not None:
            middlewares.append(
                TraceLoggingMiddleware(
                    trace_dir=trace_dir,
                    model_name=self.model_name,
                )
            )
        if extra_middlewares:
            middlewares.extend(extra_middlewares)

        self.runtime = AgentRuntime(
            client=self.client,
            model_name=self.model_name,
            middlewares=middlewares,
            llm_max_retries=self.llm_max_retries,
            retry_base_delay=self.retry_base_delay,
            max_tool_workers=max_tool_workers,
            stream_llm=stream_llm,
        )

    @property
    def messages(self) -> list[dict]:
        return self.ctx.messages

    @messages.setter
    def messages(self, value: list[dict]) -> None:
        self.ctx.messages = value

    @property
    def tools(self) -> dict[str, Tool]:
        return self.ctx.tools

    def register_tool(self, tool: Tool, *, overwrite: bool = False) -> None:
        """动态注册一个工具并刷新 tool_schemas；默认禁止同名工具静默覆盖内置工具。"""
        if tool.name in self.ctx.tools and not overwrite:
            raise ValueError(
                f"工具名称冲突：'{tool.name}' 已注册。若确需覆盖请显式传 overwrite=True，"
                "或为外部 MCP 工具配置 name_prefix。"
            )
        self.ctx.tools[tool.name] = tool
        self.tool_schemas = self.ctx.tool_schemas()

    def close(self) -> None:
        self.memory.history_store.close()

    _PLAN_ANCHOR_LINE_RE = re.compile(
        r"^- \[(?: |x|>|-)\] \(([^)]+)\) (.+) \[(pending|in_progress|done|skipped)\]$"
    )

    @classmethod
    def _parse_plan_anchor_text(cls, text: str) -> Optional[list[dict]]:
        """从摘要/锚点 Markdown 文本中兜底解析结构化 plan 清单。"""
        marker = "### 当前活跃执行计划（自动锚定）"
        idx = text.rfind(marker)
        if idx == -1:
            return None
        block = text[idx + len(marker) :]
        items: list[dict] = []
        for raw_line in block.splitlines():
            line = raw_line.strip()
            if not line:
                if items:
                    break
                continue
            m = cls._PLAN_ANCHOR_LINE_RE.match(line)
            if m:
                items.append(
                    {
                        "id": m.group(1).strip(),
                        "title": m.group(2).strip(),
                        "status": m.group(3).strip(),
                    }
                )
            elif items:
                break
        return items or None

    @staticmethod
    def _extract_latest_plan(messages: list[dict]) -> Optional[list[dict]]:
        """从恢复的消息记录中逆序提取最近一次成功执行的 update_plan 清单。"""
        tool_outputs: dict[str, str] = {}
        for msg in messages:
            if msg.get("role") == "tool" and msg.get("tool_call_id"):
                tool_outputs[str(msg["tool_call_id"])] = str(msg.get("content") or "")

        for msg in reversed(messages):
            if msg.get("role") != "assistant":
                continue
            tool_calls = msg.get("tool_calls") or []
            for tc in reversed(tool_calls):
                if not isinstance(tc, dict):
                    continue
                fn = tc.get("function") or {}
                if not isinstance(fn, dict) or fn.get("name") != "update_plan":
                    continue
                tc_id = str(tc.get("id") or "")
                out = tool_outputs.get(tc_id, "")
                # 兼容未被拒绝且可能已被 Level 1 微压缩归档的 update_plan 输出
                if (
                    out
                    and not out.startswith("当前计划已更新")
                    and not out.startswith("[已归档工具输出:")
                ):
                    continue
                try:
                    parsed = json.loads(fn.get("arguments") or "{}")
                except (json.JSONDecodeError, TypeError):
                    continue
                items = parsed.get("items") if isinstance(parsed, dict) else None
                if isinstance(items, list) and items:
                    restored_plan: list[dict] = []
                    for it in items:
                        if isinstance(it, dict) and it.get("id") and it.get("title"):
                            restored_plan.append(
                                {
                                    "id": str(it["id"]).strip(),
                                    "title": str(it["title"]).strip(),
                                    "status": str(it.get("status") or "pending"),
                                }
                            )
                    if restored_plan:
                        return restored_plan
        return None

    def resume_session(self, session_id: str) -> int:
        """从指定 session_id 恢复上下文（优先加载最新有效 Checkpoint + 增量重放，修复孤儿 tool_call_id 并还原最新计划）。"""
        store = self.memory.history_store
        checkpoint = store.get_latest_checkpoint(session_id)

        # 始终清空上一会话的内存摘要状态，杜绝跨会话摘要泄漏
        if hasattr(self.memory, "context"):
            self.memory.context._current_summary = ""
            self.memory.context.compression_count = 0

        system_msg = (
            self.ctx.messages[0]
            if self.ctx.messages and self.ctx.messages[0].get("role") == "system"
            else {"role": "system", "content": self._system_prompt}
        )
        restored_body: list[dict] = []
        after_id = 0
        summary = ""

        if checkpoint:
            summary = checkpoint.get("summary") or ""
            try:
                snap_msgs = json.loads(checkpoint.get("messages_json") or "[]")
            except (json.JSONDecodeError, TypeError):
                snap_msgs = []
            # 仅当快照 messages_json 合法且非空时才推进 after_id，防止空/损坏快照导致静默丢历史
            if isinstance(snap_msgs, list) and snap_msgs:
                after_id = int(checkpoint.get("last_message_id") or 0)
                if summary and hasattr(self.memory, "context"):
                    self.memory.context._current_summary = summary
                if snap_msgs[0].get("role") == "system":
                    restored_body.extend(snap_msgs[1:])
                else:
                    restored_body.extend(snap_msgs)

        incremental_rows = store.get_session_messages(session_id, after_id=after_id)
        restored_body.extend(db_rows_to_openai_messages(incremental_rows))
        repaired_body = repair_orphan_tool_calls(restored_body)

        self.session_id = session_id
        self.ctx.session_id = session_id
        self.ctx.messages = [system_msg] + repaired_body

        restored_plan = self._extract_latest_plan(repaired_body)
        if restored_plan is None and summary:
            restored_plan = self._parse_plan_anchor_text(summary)
        if restored_plan is None:
            for msg in reversed(repaired_body):
                c = msg.get("content")
                if isinstance(c, str) and "### 当前活跃执行计划（自动锚定）" in c:
                    restored_plan = self._parse_plan_anchor_text(c)
                    if restored_plan:
                        break
        if restored_plan is not None:
            self.ctx.metadata["plan"] = restored_plan
        else:
            self.ctx.metadata.pop("plan", None)

        if hasattr(self.memory, "last_prompt_tokens"):
            self.memory.last_prompt_tokens = None
            self.memory._last_measured_msg_count = 0
        return len(repaired_body)

    def continue_last_session(self) -> Optional[tuple[str, int]]:
        """恢复最近一次会话；无历史会话时返回 None。"""
        latest_id = self.memory.history_store.get_latest_session_id()
        if not latest_id:
            return None
        count = self.resume_session(latest_id)
        return (latest_id, count)

    def run_stream(
        self,
        user_input: str,
        cancel_token: Optional[CancellationToken] = None,
    ) -> Iterator[RuntimeEvent]:
        """事件流执行入口，供 CLI / 上层 UI 实时消费。"""
        if cancel_token is not None:
            self.ctx.cancel_token = cancel_token
        else:
            self.ctx.cancel_token.reset()
        yield from self.runtime.run_turn(self.ctx, user_input)

    def run(
        self,
        user_input: str,
        cancel_token: Optional[CancellationToken] = None,
    ) -> str:
        """同步阻塞执行入口（向后兼容），返回本轮最终文本回复。"""
        final_reply = ""
        for event in self.run_stream(user_input, cancel_token=cancel_token):
            if isinstance(event, TurnFinished):
                final_reply = event.final_reply
        return final_reply


__all__ = ["Agent", "RunBudget"]
