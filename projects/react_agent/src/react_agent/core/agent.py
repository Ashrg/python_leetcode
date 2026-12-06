import json
from datetime import datetime

from openai import OpenAI

from react_agent.memory.memory_manager import MemoryManager
from react_agent.config import (
    API_KEY,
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
    NEIGHBOR_WINDOW,
    RETRIEVAL_MODEL,
    RRF_K,
    SEARCH_TOP_K,
    USER_MD_PATH,
    BASE_URL,
    MODEL_NAME,
)
from react_agent.tools.tools import Tool


class Agent:

    def __init__(self, tools, memory_manager=None):
        self.client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
        self.model_name = MODEL_NAME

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
            "你可以使用工具来读写文件、管理长期记忆。\n"
            "当你发现用户表达了偏好、使用了特定的技术栈或项目结构、"
            "或告知了值得跨会话保留的信息时，请主动调用 manage_user_memory 记录。"
        )

        self.messages: list[dict] = [
            {"role": "system", "content": self._system_prompt}
        ]
    
    def close(self):
        self.memory.history_store.close()

    #处理单次user_input
    def run(self, user_input: str) -> str:

        #   Layer 1：上下文压缩检查

        if self.memory.should_compress(self.messages):
            self.messages, count = self.memory.compress(self.messages)
            print(f"[记忆系统] 上下文已压缩,为本次对话第{count}轮压缩")

        #   Layer 2：历史检索召回

        if self.memory.should_retrieve(user_input):
            recalled = self.memory.retrieve_from_history(user_input)
            if recalled:
                print(f"[记忆系统] 历史检索召回完成，长度 ≈ {len(recalled)} 字符")
        else:
            self.memory._recalled_text = ""

        if self.memory._recalled_text:
            augmented_input = (
                f"## 相关历史记录\n\n{self.memory._recalled_text}\n\n"
                f"## 用户当前输入\n\n{user_input}"
            )
        else:
            augmented_input = user_input

        self.messages.append({"role": "user", "content": augmented_input})
        msg_id = self.memory.history_store.insert(self.session_id, "user", user_input)  # 存原始输入
        self.memory.embed_message(msg_id, "user", user_input)

       

        # ReAct 循环
        while True:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=self.messages,
                tools=self.tool_schemas,
            )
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
                    tool_args = json.loads(tc.function.arguments)

                    tool = self.tools.get(tool_name)
                    if tool is None:
                        result = f"错误：未知工具 {tool_name}"
                    else:
                        result = tool.execute(**tool_args)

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
