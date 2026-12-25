from __future__ import annotations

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
    MODEL_NAME,
    NEIGHBOR_WINDOW,
    RETRIEVAL_MODEL,
    RRF_K,
    SEARCH_TOP_K,
    USER_MD_PATH,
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
        )

        self.session_id = datetime.now().strftime("%Y%m%d-%H%M%S")

        # 基础 system prompt（长期记忆由 main.py 在 session 启动时注入，一个 session 中只注入一次）
        self._system_prompt = (
            "你是一个得力的 AI 助手。遵循 ReAct 工作流程。\n"
            "你可以使用工具来读写文件、执行 bash 命令、按需检索历史对话（search_history）、以及管理长期记忆（manage_user_memory）。\n"
            "当用户提到之前做过的事、要求回忆过往讨论或引用当前上下文里没有的旧信息时，"
            "请主动调用 search_history 检索历史记录；平时无需调用。\n"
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
            PersistenceMiddleware(self.memory),
        ]
        if extra_middlewares:
            middlewares.extend(extra_middlewares)

        self.runtime = AgentRuntime(
            client=self.client,
            model_name=self.model_name,
            middlewares=middlewares,
            llm_max_retries=self.llm_max_retries,
            retry_base_delay=self.retry_base_delay,
            max_tool_workers=max_tool_workers,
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

    def register_tool(self, tool: Tool) -> None:
        """动态注册一个工具并刷新 tool_schemas。"""
        self.ctx.tools[tool.name] = tool
        self.tool_schemas = self.ctx.tool_schemas()

    def close(self) -> None:
        self.memory.history_store.close()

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
