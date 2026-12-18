from __future__ import annotations

import json
import random
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from openai import (
    APIConnectionError,
    APITimeoutError,
    BadRequestError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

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


@dataclass
class RunBudget:
    """单轮 ReAct 运行预算（防失控、防死循环烧钱）。"""

    max_steps: int = 15
    max_total_tokens: int = 120_000
    max_wall_seconds: float = 300.0
    max_consecutive_tool_errors: int = 4


def _is_context_length_error(exc: Exception) -> bool:
    """判断异常是否属于上下文超长错误。"""
    text = str(exc).lower()
    if "context_length_exceeded" in text or "maximum context length" in text:
        return True
    code = getattr(exc, "code", None)
    return code == "context_length_exceeded"


def _is_transient_llm_error(exc: Exception) -> bool:
    """判断异常是否属于可重试的瞬时网络/限流/5xx 错误。"""
    if isinstance(exc, (RateLimitError, APITimeoutError, APIConnectionError, InternalServerError)):
        return True
    status_code = getattr(exc, "status_code", None)
    return isinstance(status_code, int) and (status_code == 429 or status_code >= 500)


def _normalize_tool_signature(tool_name: str, raw_args: str) -> tuple[str, str]:
    """将工具调用规范化为签名，用于死循环（Doom Loop）检测。"""
    try:
        parsed = json.loads(raw_args) if raw_args and raw_args.strip() else {}
        canonical = json.dumps(parsed, sort_keys=True, ensure_ascii=False)
    except (json.JSONDecodeError, TypeError):
        canonical = str(raw_args).strip()
    return (tool_name, canonical)


def _is_tool_error_result(result: str) -> bool:
    """启发式判断工具返回文本是否表示执行失败。"""
    if not result:
        return False
    stripped = result.strip()
    if stripped.startswith(("错误：", "安全拦截：", "工具 '")):
        return True
    if stripped.startswith("exit_code:"):
        first_line = stripped.splitlines()[0]
        code_str = first_line.split(":", 1)[1].strip()
        return code_str != "0"
    return False


class Agent:

    def __init__(
        self,
        tools,
        memory_manager=None,
        client: Optional[OpenAI] = None,
        max_iterations: int = 15,
        budget: Optional[RunBudget] = None,
        llm_max_retries: int = 3,
        retry_base_delay: float = 1.0,
    ):
        self.client = client or OpenAI(api_key=API_KEY, base_url=BASE_URL)
        self.model_name = MODEL_NAME
        self.max_iterations = max(1, max_iterations)
        self.budget = budget or RunBudget(max_steps=self.max_iterations)
        self.llm_max_retries = max(0, llm_max_retries)
        self.retry_base_delay = max(0.0, retry_base_delay)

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

    def _persist_assistant_reply(self, reply: str) -> str:
        """持久化普通 assistant 回复并写入上下文。"""
        self.messages.append({"role": "assistant", "content": reply})
        msg_id = self.memory.history_store.insert(self.session_id, "assistant", reply)
        self.memory.embed_message(msg_id, "assistant", reply)
        return reply

    def _call_llm_with_retry(self):
        """带分类重试与上下文超长自愈的 LLM 调用。"""
        compacted_on_overflow = False
        attempt = 0

        while True:
            try:
                return self.client.chat.completions.create(
                    model=self.model_name,
                    messages=self.messages,
                    tools=self.tool_schemas,
                )
            except Exception as exc:  # noqa: BLE001 — 分类处理瞬时错误与上下文超长
                if _is_context_length_error(exc) and not compacted_on_overflow:
                    compacted_on_overflow = True
                    self.messages, report = self.memory.ensure_within_budget(
                        self.messages, force_summary=True
                    )
                    print(
                        f"[Runtime] 捕获上下文超长错误，已触发强制压缩({report.level}: "
                        f"{report.tokens_before} -> {report.tokens_after} tokens)并重试"
                    )
                    continue

                if _is_transient_llm_error(exc) and attempt < self.llm_max_retries:
                    attempt += 1
                    delay = self.retry_base_delay * (2 ** (attempt - 1))
                    if delay > 0:
                        delay += random.uniform(0.0, min(0.3, delay * 0.25))
                        time.sleep(delay)
                    print(
                        f"[Runtime] 模型接口瞬时异常（{type(exc).__name__}），"
                        f"正在进行第 {attempt}/{self.llm_max_retries} 次重试..."
                    )
                    continue

                raise

    #处理单次user_input
    def run(self, user_input: str) -> str:
        # 持久化原始用户输入，保持上下文前缀纯净
        # 历史检索已改为工具 search_history，由主 Agent 按需自主调用（平时 0 额外延迟、0 误召回）
        self.messages.append({"role": "user", "content": user_input})
        msg_id = self.memory.history_store.insert(self.session_id, "user", user_input)  # 存原始输入
        self.memory.embed_message(msg_id, "user", user_input)

        started_at = time.monotonic()
        turn_total_tokens = 0
        consecutive_tool_errors = 0
        recent_failed_sigs: deque[tuple[str, str]] = deque(maxlen=6)

        # 有界 ReAct 循环（每步执行预算检查 + 循环内三级压缩）
        for _step in range(1, self.budget.max_steps + 1):
            elapsed = time.monotonic() - started_at
            if elapsed > self.budget.max_wall_seconds:
                return self._persist_assistant_reply(
                    f"已超过单轮最大运行耗时预算（{self.budget.max_wall_seconds:.0f}s），已安全中止当前任务。"
                )

            if turn_total_tokens >= self.budget.max_total_tokens:
                return self._persist_assistant_reply(
                    f"已达到单轮累计 Token 预算上限（{self.budget.max_total_tokens}），已安全中止当前任务。"
                )

            # Layer 1：循环内每次 LLM 调用前检查上下文预算（三级漏斗：微压缩 -> 摘要 -> 紧急截断）
            self.messages, report = self.memory.ensure_within_budget(self.messages)
            if report.level == "micro":
                print(
                    f"[记忆系统] 已触发微压缩：归档 {report.archived_tool_count} 条旧工具输出"
                    f"（{report.tokens_before} -> {report.tokens_after} tokens）"
                )
            elif report.level == "summary":
                print(
                    f"[记忆系统] 上下文已压缩,为本次对话第{report.summary_round}轮压缩"
                    f"（{report.tokens_before} -> {report.tokens_after} tokens）"
                )
            elif report.level == "emergency":
                print(
                    f"[记忆系统] 已触发紧急硬截断兜底"
                    f"（{report.tokens_before} -> {report.tokens_after} tokens）"
                )

            try:
                response = self._call_llm_with_retry()
            except Exception as exc:  # noqa: BLE001 — 不可恢复异常转为可读提示，不崩溃退出
                return f"错误：调用模型接口失败（{type(exc).__name__}: {exc}）"

            usage = getattr(response, "usage", None)
            prompt_tokens = getattr(usage, "prompt_tokens", None) if usage is not None else None
            completion_tokens = getattr(usage, "completion_tokens", None) if usage is not None else None
            if isinstance(prompt_tokens, int) and prompt_tokens > 0:
                self.memory.update_token_usage(prompt_tokens, len(self.messages))
                turn_total_tokens += prompt_tokens
            if isinstance(completion_tokens, int) and completion_tokens > 0:
                turn_total_tokens += completion_tokens

            choice = response.choices[0]

            if choice.finish_reason == "stop":
                reply = choice.message.content or ""
                return self._persist_assistant_reply(reply)

            tool_calls = choice.message.tool_calls
            if tool_calls:
                assistant_msg = choice.message.model_dump()
                self.messages.append(assistant_msg)
                # 完整持久化 assistant(tool_calls)，为会话恢复打牢数据基础
                self.memory.history_store.insert(
                    self.session_id,
                    "assistant",
                    assistant_msg.get("content") or "",
                    tool_calls_json=json.dumps(
                        assistant_msg.get("tool_calls") or [],
                        ensure_ascii=False,
                    ),
                )

                doom_loop_triggered: Optional[str] = None
                for tc in tool_calls:
                    tool_name = tc.function.name
                    raw_args = tc.function.arguments
                    tool = self.tools.get(tool_name)
                    if tool is None:
                        result = f"错误：未知工具 {tool_name}"
                    else:
                        result = tool.safe_execute(raw_args)

                    if _is_tool_error_result(result):
                        consecutive_tool_errors += 1
                        sig = _normalize_tool_signature(tool_name, raw_args)
                        recent_failed_sigs.append(sig)
                        repeat_count = sum(1 for s in recent_failed_sigs if s == sig)
                        if repeat_count == 2:
                            result += (
                                "\n[Runtime 提示] 你已连续 2 次以相同参数调用此工具并失败，"
                                "请停止盲目重试，先分析根因或改用其他方案。"
                            )
                        elif repeat_count >= 3:
                            doom_loop_triggered = (
                                f"检测到死循环：工具 '{tool_name}' 连续 3 次以相同参数调用失败，已熔断中止当前任务。"
                            )
                    else:
                        consecutive_tool_errors = 0

                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    })
                    msg_id = self.memory.history_store.insert(
                        self.session_id,
                        "tool",
                        result,
                        tool_name=tool_name,
                        tool_call_id=tc.id,
                    )
                    self.memory.embed_message(msg_id, "tool", result)

                if doom_loop_triggered:
                    return self._persist_assistant_reply(doom_loop_triggered)

                if consecutive_tool_errors >= self.budget.max_consecutive_tool_errors:
                    return self._persist_assistant_reply(
                        f"连续工具调用失败已达上限（{self.budget.max_consecutive_tool_errors} 次），"
                        "已安全熔断，请检查错误详情后重试。"
                    )
            else:
                reply = choice.message.content or ""
                return self._persist_assistant_reply(reply)

        timeout_reply = (
            f"已达到单轮最大推理步数上限（{self.budget.max_steps} 步），已安全中止当前任务。"
        )
        return self._persist_assistant_reply(timeout_reply)
