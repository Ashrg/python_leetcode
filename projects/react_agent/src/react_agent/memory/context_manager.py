from __future__ import annotations

import re
from typing import Optional

from openai import OpenAI

from react_agent.memory.types import CompactionReport

_ARCHIVED_TOOL_PREFIX = "[已归档工具输出:"
_SPILLOVER_PATH_RE = re.compile(r"完整原文已保存至:\s*([^\s，,\]]+)")

COMPRESSION_SYSTEM_PROMPT = (
    "你是一个对话压缩器。你的任务是将一段对话历史压缩为一份结构化的摘要。\n\n"
    "请从对话中提取以下关键信息，用简洁的 markdown 列表输出：\n"
    "- **用户目标**：用户想要完成什么任务？有什么偏好或约束？\n"
    "- **关键决策**：已经做出的重要决策或选择的方案\n"
    "- **工具调用摘要**：使用了哪些工具？操作了哪些文件？关键结果是什么？\n"
    "- **重要信息**：发现的事实、文件路径、数据内容要点\n"
    "- **当前进展**：任务进行到哪一步了？接下来要做什么？\n\n"
    "要求：\n"
    "- 只保留有价值的信息，忽略闲聊和重复内容\n"
    "- 每条信息尽量精简，但要保留具体细节（如文件路径、关键数值）\n"
    "- 如果对话历史中已经包含旧的摘要，请将其合并到新摘要中，避免信息丢失\n"
    "- 直接用 markdown 输出摘要，不要加开场白或结尾语"
)


class ContextManager:
    """Working Memory 管理器：负责精确 Token 追踪与三级压缩漏斗。"""

    def __init__(
        self,
        client: OpenAI,
        model_name: str,
        max_context_tokens: int = 4000,
        keep_recent_messages: int = 10,
        micro_compact_ratio: float = 0.65,
        summary_compact_ratio: float = 0.80,
        emergency_trim_ratio: float = 0.94,
        keep_recent_tool_results: int = 4,
        micro_compact_min_chars: int = 400,
    ) -> None:
        self.client = client
        self.model_name = model_name
        self.max_context_tokens = max_context_tokens
        self.keep_recent_messages = keep_recent_messages
        self.micro_compact_ratio = micro_compact_ratio
        self.summary_compact_ratio = summary_compact_ratio
        self.emergency_trim_ratio = emergency_trim_ratio
        self.keep_recent_tool_results = max(0, keep_recent_tool_results)
        self.micro_compact_min_chars = max(50, micro_compact_min_chars)

        self.compression_count: int = 0
        self._current_summary: str = ""
        self.last_prompt_tokens: Optional[int] = None
        self._last_measured_msg_count: int = 0

    def estimate_tokens(self, messages: list[dict]) -> int:
        """粗略估算消息列表的 token 数（按字符数的一半估算）。"""
        total_chars = 0
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total_chars += len(content)
            if msg.get("tool_calls"):
                total_chars += len(str(msg["tool_calls"]))
        return total_chars // 2

    def update_token_usage(self, prompt_tokens: int, message_count: int = 0) -> None:
        """记录最近一次 API 返回的真实 prompt_tokens 及其对应的消息数。"""
        if isinstance(prompt_tokens, int) and prompt_tokens > 0:
            self.last_prompt_tokens = prompt_tokens
            self._last_measured_msg_count = max(0, message_count)

    def current_token_count(self, messages: list[dict]) -> int:
        """优先基于 API 返回的真实 prompt_tokens 统计上下文大小，缺失时回退到字符估算。"""
        if self.last_prompt_tokens is not None:
            delta_messages = (
                messages[self._last_measured_msg_count:]
                if len(messages) > self._last_measured_msg_count
                else []
            )
            return self.last_prompt_tokens + self.estimate_tokens(delta_messages)
        return self.estimate_tokens(messages)

    def should_compress(self, messages: list[dict]) -> bool:
        """判断是否需要触发压缩（向后兼容接口）。"""
        return self.current_token_count(messages) > self.max_context_tokens

    @staticmethod
    def _build_tool_call_name_map(messages: list[dict]) -> dict[str, str]:
        """从 assistant.tool_calls 中提取 tool_call_id -> tool_name 映射，供微压缩占位符附带线索。"""
        name_map: dict[str, str] = {}
        for msg in messages:
            if msg.get("role") != "assistant":
                continue
            for tc in msg.get("tool_calls") or []:
                if not isinstance(tc, dict):
                    continue
                tc_id = tc.get("id")
                fn = tc.get("function") or {}
                fn_name = fn.get("name") if isinstance(fn, dict) else None
                if tc_id and fn_name:
                    name_map[str(tc_id)] = str(fn_name)
        return name_map

    def micro_compact_tool_outputs(
        self, messages: list[dict]
    ) -> tuple[list[dict], int]:
        """Level 1 微压缩（零 LLM 开销）：将较旧的超长 tool 输出替换为带线索的轻量归档占位符。"""
        tool_indices = [
            idx for idx, msg in enumerate(messages) if msg.get("role") == "tool"
        ]
        if len(tool_indices) <= self.keep_recent_tool_results:
            return messages, 0

        compactable_indices = (
            set(tool_indices[: len(tool_indices) - self.keep_recent_tool_results])
            if self.keep_recent_tool_results > 0
            else set(tool_indices)
        )
        name_map = self._build_tool_call_name_map(messages)

        archived_count = 0
        rebuilt: list[dict] = []
        for idx, msg in enumerate(messages):
            if idx in compactable_indices:
                content = msg.get("content", "")
                if (
                    isinstance(content, str)
                    and len(content) > self.micro_compact_min_chars
                    and not content.startswith(_ARCHIVED_TOOL_PREFIX)
                ):
                    tc_id = str(msg.get("tool_call_id") or "")
                    tool_name = msg.get("name") or name_map.get(tc_id) or "unknown"
                    preview = " ".join(content[:80].split())
                    spill_match = _SPILLOVER_PATH_RE.search(content)
                    spill_note = (
                        f", 完整落盘文件={spill_match.group(1)}"
                        if spill_match is not None
                        else ""
                    )
                    new_msg = dict(msg)
                    new_msg["content"] = (
                        f"{_ARCHIVED_TOOL_PREFIX} tool={tool_name}, 原长 {len(content)} 字符"
                        f"{spill_note}, 预览=\"{preview}...\"] 已存入历史库，如需查看细节可调用 "
                        "read_file/grep_search（若有落盘文件）或 search_history(include_current_session=True)。"
                    )
                    rebuilt.append(new_msg)
                    archived_count += 1
                    continue
            rebuilt.append(msg)

        if archived_count > 0:
            self.last_prompt_tokens = None
            self._last_measured_msg_count = 0

        return rebuilt, archived_count

    def _emergency_trim(self, messages: list[dict]) -> list[dict]:
        """Level 3 紧急硬截断兜底：保留 system + 摘要 + 最近少量完整消息，并按剩余预算收口。"""
        system_msg = messages[0] if messages and messages[0].get("role") == "system" else None
        body = messages[1:] if system_msg else list(messages)

        keep_tail = max(2, min(4, self.keep_recent_messages))
        if len(body) > keep_tail:
            split_point = len(body) - keep_tail
            while split_point > 0 and body[split_point].get("role") == "tool":
                split_point -= 1
            tail = body[split_point:]
        else:
            tail = body

        rebuilt: list[dict] = []
        if system_msg:
            rebuilt.append(system_msg)
        if self._current_summary:
            rebuilt.extend([
                {
                    "role": "user",
                    "content": (
                        "[系统自动提示:由于对话过长,早期的聊天折叠为以下摘要。请仔细阅读作为上下文背景]\n\n"
                        f"{self._current_summary}"
                    ),
                },
                {
                    "role": "assistant",
                    "content": "[系统自动回复: 收到指令我已经读取并牢记了上述历史背景摘要，将结合这些信息继续为您服务。请问现在需要我做什么]",
                },
            ])

        # 按剩余 token 预算动态分摊每条 tail 消息的字符上限（1 token ≈ 2 chars）
        fixed_tokens = self.estimate_tokens(rebuilt)
        remaining_tokens = max(200, self.max_context_tokens - fixed_tokens)
        per_msg_char_cap = max(
            120,
            min(
                max(400, self.max_context_tokens // 2),
                (remaining_tokens * 2) // max(1, len(tail)),
            ),
        )
        trimmed_tail: list[dict] = []
        for msg in tail:
            content = msg.get("content", "")
            if isinstance(content, str) and len(content) > per_msg_char_cap:
                new_msg = dict(msg)
                new_msg["content"] = (
                    f"{content[:per_msg_char_cap]}\n... [紧急截断，原长 {len(content)} 字符]"
                )
                trimmed_tail.append(new_msg)
            else:
                trimmed_tail.append(msg)
        rebuilt.extend(trimmed_tail)

        # 若仍超预算（例如含大段 tool_calls 参数），继续收紧最早的可截断内容直到压入上限
        while self.estimate_tokens(rebuilt) > self.max_context_tokens and per_msg_char_cap > 80:
            per_msg_char_cap = max(80, per_msg_char_cap // 2)
            for idx in range(len(rebuilt) - len(trimmed_tail), len(rebuilt)):
                content = rebuilt[idx].get("content", "")
                if isinstance(content, str) and len(content) > per_msg_char_cap:
                    new_msg = dict(rebuilt[idx])
                    new_msg["content"] = (
                        f"{content[:per_msg_char_cap]}\n... [紧急截断]"
                    )
                    rebuilt[idx] = new_msg

        self.last_prompt_tokens = None
        self._last_measured_msg_count = 0
        return rebuilt

    def ensure_within_budget(
        self,
        messages: list[dict],
        *,
        force_summary: bool = False,
    ) -> tuple[list[dict], CompactionReport]:
        """三级压缩漏斗：Level 1 微压缩 → Level 2 增量摘要 → Level 3 紧急硬截断。"""
        tokens_before = self.current_token_count(messages)
        limit = self.max_context_tokens
        if limit <= 0:
            return messages, CompactionReport("none", tokens_before, tokens_before)

        archived_count = 0
        current_msgs = messages
        current_tokens = tokens_before

        # Level 1: 零成本微压缩
        if force_summary or current_tokens > limit * self.micro_compact_ratio:
            current_msgs, archived_count = self.micro_compact_tool_outputs(current_msgs)
            if archived_count > 0:
                current_tokens = self.current_token_count(current_msgs)
                if not force_summary and current_tokens <= limit * self.summary_compact_ratio:
                    return current_msgs, CompactionReport(
                        level="micro",
                        tokens_before=tokens_before,
                        tokens_after=current_tokens,
                        archived_tool_count=archived_count,
                    )

        # Level 2: LLM 增量结构化摘要
        did_summary = False
        if force_summary or current_tokens > limit * self.summary_compact_ratio:
            prev_round = self.compression_count
            current_msgs, new_round = self.compress(current_msgs)
            did_summary = new_round > prev_round
            current_tokens = self.current_token_count(current_msgs)
            if did_summary and current_tokens <= limit * self.emergency_trim_ratio:
                return current_msgs, CompactionReport(
                    level="summary",
                    tokens_before=tokens_before,
                    tokens_after=current_tokens,
                    archived_tool_count=archived_count,
                    summary_round=new_round,
                )

        # Level 3: 极端兜底
        if current_tokens > limit * self.emergency_trim_ratio or (
            force_summary and not did_summary and archived_count == 0
        ):
            current_msgs = self._emergency_trim(current_msgs)
            current_tokens = self.current_token_count(current_msgs)
            return current_msgs, CompactionReport(
                level="emergency",
                tokens_before=tokens_before,
                tokens_after=current_tokens,
                archived_tool_count=archived_count,
                summary_round=self.compression_count,
            )

        if archived_count > 0:
            return current_msgs, CompactionReport(
                level="micro",
                tokens_before=tokens_before,
                tokens_after=current_tokens,
                archived_tool_count=archived_count,
            )

        return current_msgs, CompactionReport("none", tokens_before, current_tokens)

    def compress(self, messages: list[dict]) -> tuple[list[dict], int]:
        """将消息列表中的旧消息压缩为增量结构化摘要。"""
        system_msg = messages[0] if messages and messages[0]["role"] == "system" else None
        body_messages = messages[1:] if system_msg else messages

        if len(body_messages) <= self.keep_recent_messages:
            return messages, self.compression_count

        # 保护 assistant(tool_calls) 与其后续 tool 结果不被切分拆散
        split_point = len(body_messages) - self.keep_recent_messages
        while split_point > 0 and body_messages[split_point].get("role") == "tool":
            split_point -= 1
        if split_point <= 0:
            return messages, self.compression_count

        old_messages = body_messages[:split_point]
        recent_messages = body_messages[split_point:]

        clean_old_message = []
        for msg in old_messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                if "[系统自动提示:" in content or "[系统自动回复:" in content:
                    continue
            clean_old_message.append(msg)

        # 防止二轮压缩时仅剩旧摘要节点（clean_old_message 为空）导致每步无意义重摘要死循环
        if not clean_old_message:
            return messages, self.compression_count

        new_summary = self._generate_summary(
            clean_old_message,
            previous_summary=self._current_summary,
        )
        # 摘要模型瞬时报错时绝不覆盖原有 _current_summary 或丢弃旧消息，交由 Level 3 兜底
        if not new_summary:
            return messages, self.compression_count

        self._current_summary = new_summary
        self.compression_count += 1

        memory_node = [
            {
                "role": "user",
                "content": (
                    "[系统自动提示:由于对话过长,早期的聊天折叠为以下摘要。请仔细阅读作为上下文背景]\n\n"
                    f"{new_summary}"
                ),
            },
            {
                "role": "assistant",
                "content": "[系统自动回复: 收到指令我已经读取并牢记了上述历史背景摘要，将结合这些信息继续为您服务。请问现在需要我做什么]",
            },
        ]

        rebuilt = []
        if system_msg:
            rebuilt.append(system_msg)
        rebuilt.extend(memory_node)
        rebuilt.extend(recent_messages)

        self.last_prompt_tokens = None
        self._last_measured_msg_count = 0

        return rebuilt, self.compression_count

    def _generate_summary(self, messages: list[dict], previous_summary: str) -> Optional[str]:
        """调用 LLM 将一段消息列表压缩为结构化摘要；失败返回 None 以保护已有摘要不被破坏。"""
        simplified = []
        for msg in messages:
            role = msg.get("role", "")
            content = msg.get("content", "")
            tool_calls = msg.get("tool_calls") or []
            if not content and not tool_calls:
                continue

            if role == "system":
                simplified.append(f"[系统指令] {content}")
            elif role == "user":
                simplified.append(f"[用户] {content}")
            elif role == "assistant":
                parts: list[str] = []
                if content:
                    parts.append(f"[助手] {content}")
                for tc in tool_calls:
                    if not isinstance(tc, dict):
                        continue
                    fn = tc.get("function") or {}
                    if isinstance(fn, dict):
                        fn_name = fn.get("name", "?")
                        fn_args = str(fn.get("arguments", ""))[:160]
                        parts.append(f"[助手调用工具] {fn_name}({fn_args})")
                if parts:
                    simplified.append("\n".join(parts))
            elif role == "tool":
                simplified.append(f"[工具结果] {content}")
            else:
                simplified.append(f"[{role}] {content}")

        conversation_text = "\n\n".join(simplified)
        max_input_chars = max(12_000, self.max_context_tokens * 6)
        if len(conversation_text) > max_input_chars:
            conversation_text = (
                "... [早期超长记录已截断]\n\n" + conversation_text[-max_input_chars:]
            )

        if previous_summary:
            user_content = (
                f"## 历史摘要（上一次压缩的结果）\n\n"
                f"{previous_summary}\n\n"
                f"## 新对话记录\n\n"
                f"{conversation_text}\n\n"
                "请将以上历史摘要与新对话记录合并，输出一份全新的结构化摘要。"
            )
        else:
            user_content = (
                f"## 新对话记录\n\n"
                f"{conversation_text}\n\n"
                "请将以上对话记录压缩为结构化的摘要。"
            )

        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": COMPRESSION_SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
            )
            choices = getattr(response, "choices", None) or []
            if not choices:
                return None
            summary = (getattr(choices[0].message, "content", None) or "").strip()
            return summary or None
        except Exception:  # noqa: BLE001 — 压缩失败返回 None，保留原上下文与原摘要交由上层兜底
            return None
