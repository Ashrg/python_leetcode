from __future__ import annotations

from datetime import datetime
from typing import Optional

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
from react_agent.tools.tools import Tool


class Agent:

    def __init__(
        self,
        tools,
        memory_manager=None,
        client: Optional[OpenAI] = None,
        max_iterations: int = 15,
    ):
        self.client = client or OpenAI(api_key=API_KEY, base_url=BASE_URL)
        self.model_name = MODEL_NAME
        self.max_iterations = max(1, max_iterations)

        #tools 模块
        self.tools: dict[str, Tool] = {tool.name: tool for tool in tools}
        self.tool_schemas = [tool.get_openai_schema() for tool in tools]

        #Memory 模块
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

        # 基础 system prompt（长期记忆由 main.py 在 session 启动时注入，一个session中只注入一次） 
        self._system_prompt = (
            "你是一个得力的 AI 助手。遵循 ReAct 工作流程。\n"
            "你可以使用工具来读写文件、执行 bash 命令、按需检索历史对话（search_history）、以及管理长期记忆（manage_user_memory）。\n"
            "当用户提到之前做过的事、要求回忆过往讨论或引用当前上下文里没有的旧信息时，"
            "请主动调用 search_history 检索历史记录；平时无需调用。\n"
            "当你发现用户表达了偏好、使用了特定的技术栈或项目结构、"
            "或告知了值得跨会话保留的信息时，请主动调用 manage_user_memory 记录。"
        )

        self.messages: list[dict] = [
            {"role": "system", "content": self._system_prompt}
        ]

    def register_tool(self, tool: Tool) -> None:
        """动态注册一个工具并刷新 tool_schemas。"""
        self.tools[tool.name] = tool
        self.tool_schemas = [t.get_openai_schema() for t in self.tools.values()]
    
    def close(self):
        self.memory.history_store.close()

    #处理单次user_input
    def run(self, user_input: str) -> str:

        #   Layer 1：上下文压缩检查

        if self.memory.should_compress(self.messages):
            self.messages, count = self.memory.compress(self.messages)
            print(f"[记忆系统] 上下文已压缩,为本次对话第{count}轮压缩")

        # 持久化原始用户输入，保持上下文前缀纯净
        # 历史检索已改为工具 search_history，由主 Agent 按需自主调用（平时 0 额外延迟、0 误召回）
        self.messages.append({"role": "user", "content": user_input})
        msg_id = self.memory.history_store.insert(self.session_id, "user", user_input)  # 存原始输入
        self.memory.embed_message(msg_id, "user", user_input)

        # 有界 ReAct 循环
        for _ in range(self.max_iterations):
            try:
                response = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=self.messages,
                    tools=self.tool_schemas,
                )
            except Exception as exc:  # noqa: BLE001 — API 异常转为可读提示，不崩溃退出
                return f"错误：调用模型接口失败（{type(exc).__name__}: {exc}）"

            usage = getattr(response, "usage", None)
            prompt_tokens = getattr(usage, "prompt_tokens", None) if usage is not None else None
            if isinstance(prompt_tokens, int) and prompt_tokens > 0:
                self.memory.update_token_usage(prompt_tokens, len(self.messages))

            choice = response.choices[0]

            if choice.finish_reason == "stop":
                reply = choice.message.content or ""
                self.messages.append({"role": "assistant", "content": reply})
                msg_id = self.memory.history_store.insert(self.session_id, "assistant", reply)
                self.memory.embed_message(msg_id, "assistant", reply)
                return reply

            tool_calls = choice.message.tool_calls
            if tool_calls:
                self.messages.append(choice.message.model_dump())

                for tc in tool_calls:
                    tool_name = tc.function.name
                    tool = self.tools.get(tool_name)
                    if tool is None:
                        result = f"错误：未知工具 {tool_name}"
                    else:
                        result = tool.safe_execute(tc.function.arguments)

                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    })
                    msg_id = self.memory.history_store.insert(
                        self.session_id, "tool", result, tool_name=tool_name
                    )
                    self.memory.embed_message(msg_id, "tool", result)
            else:
                reply = choice.message.content or ""
                self.messages.append({"role": "assistant", "content": reply})
                msg_id = self.memory.history_store.insert(self.session_id, "assistant", reply)
                self.memory.embed_message(msg_id, "assistant", reply)
                return reply

        timeout_reply = (
            f"已达到单轮最大推理步数上限（{self.max_iterations} 步），已安全中止当前任务。"
        )
        self.messages.append({"role": "assistant", "content": timeout_reply})
        msg_id = self.memory.history_store.insert(self.session_id, "assistant", timeout_reply)
        self.memory.embed_message(msg_id, "assistant", timeout_reply)
        return timeout_reply
