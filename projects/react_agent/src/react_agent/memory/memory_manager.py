from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from openai import OpenAI

from react_agent.memory.embedder import EmbeddingProvider, get_embedder
from react_agent.memory.history_store import HistoryStore
from react_agent.tools.file_guard import atomic_write_text

_ARCHIVED_TOOL_PREFIX = "[已归档工具输出:"


@dataclass(frozen=True)
class CompactionReport:
    """一次上下文预算检查/压缩的结果报告。"""

    level: str  # "none" | "micro" | "summary" | "emergency"
    tokens_before: int
    tokens_after: int
    archived_tool_count: int = 0
    summary_round: int = 0

# USER.md 模板
_USER_MD_TEMPLATE = """\
## 用户偏好

- （待 Agent 在对话中发现并记录）

## 项目信息

- （待 Agent 在对话中发现并记录）

## 常用约定

- （待 Agent 在对话中发现并记录）
"""


#压缩prompt 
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

#记忆整理prompt
MEMORY_SEARCH_PROMPT = (
    "你是一个解题助手，正在帮用户处理一个新问题。"
    "以下是从历史对话中检索到的一些记录，但它们的相关性存疑——"
    "可能是字面匹配到关键词，实际对解决当前问题没有帮助。\n\n"

    "【时间先后原则（极其重要）】\n"
    "每条历史记录前都标有时间戳（created_at）。"
    "当新旧记录存在冲突、或同一配置/方案/偏好发生过修改时，"
    "必须以最新时间的记录为准，不要采信已过时的旧记录（必要时可简述变更过程）。\n\n"

    "请按以下顺序判断，每个维度独立评估：\n\n"

    "0. 【事实性回忆】\n"
    "   用户是否在询问过去发生的事实？\n"
    "   比如：'我之前做了什么'、'上次创建了什么文件'、'那个配置写的什么值'。\n"
    "   如果是，直接从历史记录中提取对应的事实回答，不需要套用解题框架。\n\n"
   
    "1. 【可直接复用的结论或产出】\n"
    "   历史上是否已经做过相同或高度相似的事？\n"
    "   比如：已经写过的文件、已经做出的决策、已经验证有效的方案。\n"
    "   如果有，直接指出，用户不需要重复劳动。\n\n"

    "2. 【已知的约束和偏好】\n"
    "   历史上用户是否表达过明确的偏好、限制条件、或否定的方案？\n"
    "   这些约束在当前问题中仍然有效吗？\n\n"

    "3. 【失败的尝试和教训】\n"
    "   历史上是否有过失败的尝试、报错、或走入的误区？\n"
    "   这些对解决当前问题有没有警示作用？\n\n"

    "4. 【未完成的延续性工作】\n"
    "   当前问题是否在延续一个未完成的任务？\n"
    "   比如：文件写到一半、方案讨论到中途、用户说了'下次继续'。\n\n"

    "5. 【对解决当前问题无帮助】\n"
    "   如果以上四个维度都不适用——这些历史记录虽然匹配到了关键词，"
    "   但并不能真正帮助解决当前问题——请直接回复：\n"
    "   「当前检索记录与问题无实质关联」\n"
    "   不要为了'总得写点什么'而拼凑无关信息。\n\n"

    "输出格式：只输出有实质内容的维度（0-4），每个维度用一两句话。"
    "如果没有实质内容，只输出第5条的结论。"
    "不要开场白，不要解释你的判断过程。"
)

class MemoryManager:
    """工作记忆管理器：负责上下文 token 估算与压缩。"""

    def __init__(
        self,
        client: OpenAI,
        model_name: str,

        #deepseek的上下文长度为1M 但是为了快速查看压缩效果写少一点
        max_context_tokens: int = 4000,

        #保留的近期会话记录数量 为了快速查看压缩效果可以改少
        keep_recent_messages: int = 10,

        # 历史检索配置
        history_db_path: str = "./memory/history.db",
        retrieval_model = None,
        search_top_k: int = 10,
        neighbor_window: int = 5,
        # 稠密向量(语义检索)配置
        embed_cfg: Optional[dict] = None,      # 传给 get_embedder 的配置
        embed_top_k: int = 10,                 # 稠密路召回数
        rrf_k: int = 60,                       # RRF 融合常数
        embed_tool_results: bool = False,      # 是否嵌入工具结果
        # 长期记忆配置
        user_md_path: str = "./memory/USER.md",
        # 分级压缩与检索调优参数
        micro_compact_ratio: float = 0.65,
        summary_compact_ratio: float = 0.80,
        emergency_trim_ratio: float = 0.94,
        keep_recent_tool_results: int = 4,
        micro_compact_min_chars: int = 400,
        min_dense_score: Optional[float] = None,
        recency_decay_lambda: float = 0.03,
        max_recall_chars: int = 8000,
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
        self.min_dense_score = min_dense_score
        self.recency_decay_lambda = max(0.0, recency_decay_lambda)
        self.max_recall_chars = max(500, max_recall_chars)

        # Layer 1: 上下文压缩
        self.compression_count = 0       # 本 session 压缩次数 输出日志用
        self._current_summary = ""       # 当前累积的压缩摘要
        self.last_prompt_tokens: Optional[int] = None
        self._last_measured_msg_count: int = 0

        # Layer 2: 历史检索(稀疏 FTS5 + 稠密向量)
        self.history_store = HistoryStore(history_db_path)
        self.retrieval_model = retrieval_model or model_name
        self.search_top_k = search_top_k
        self.neighbor_window = neighbor_window
        self._recalled_text = ""         # 最近一次检索召回的内容

        # Layer 2.5: 稠密向量(语义检索)嵌入器
        self.embedder: EmbeddingProvider = get_embedder(embed_cfg)
        self.embed_top_k = embed_top_k
        self.rrf_k = rrf_k
        self.embed_tool_results = embed_tool_results

        # 若是 TF-IDF 后端,先喂已有语料建词表(BGE 后端 fit 为 no-op)
        docs = [
            m["content"]
            for m in self.history_store.iter_messages(roles=["user", "assistant"])
            if m.get("content")
        ]
        try:
            self.embedder.fit(docs)
        except Exception as e:  # noqa: BLE001 — fit 失败不阻塞主流程
            print(f"[记忆系统] 嵌入器 fit 失败: {e}")

        # Layer 3: 长期记忆（读取一次，session 内不刷新）
        self._long_term_memory = self._load_long_term_memory(user_md_path)


#--------------上下文记忆处理:对上下文的压缩-----------------#

#deepseek api文档下 token估算
#1 个英文字符 ≈ 0.3 个 token。
#1 个中文字符 ≈ 0.6 个 token。  后续考虑直接用大模型记录的token数量来判断？ 以及考虑用

    def estimate_tokens(self, messages: list[dict]) -> int:
        """
        粗略估算消息列表的 token 数。
        根据deepseek文档下说明 综合考虑token设定为 字符数量的一半
        """
        total_chars = 0
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total_chars += len(content)
            # tool_calls 字段也计入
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

    #压缩判断函数 优先使用 API 返回的 token 统计
    def should_compress(self, messages: list[dict]) -> bool:
        """判断是否需要触发压缩。"""
        return self.current_token_count(messages) > self.max_context_tokens

    def micro_compact_tool_outputs(
        self, messages: list[dict]
    ) -> tuple[list[dict], int]:
        """Level 1 微压缩（零 LLM 开销）：将较旧的超长 tool 输出替换为轻量归档占位符。"""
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
                    new_msg = dict(msg)
                    new_msg["content"] = (
                        f"{_ARCHIVED_TOOL_PREFIX} 原长 {len(content)} 字符，"
                        "已存入历史库，如需查看细节可调用 search_history]"
                    )
                    rebuilt.append(new_msg)
                    archived_count += 1
                    continue
            rebuilt.append(msg)

        if archived_count > 0:
            # 内容体积已变化，重置上次 prompt_tokens 等待下次 API 返回刷新
            self.last_prompt_tokens = None
            self._last_measured_msg_count = 0

        return rebuilt, archived_count

    def _emergency_trim(self, messages: list[dict]) -> list[dict]:
        """Level 3 紧急硬截断兜底：保留 system + 摘要 + 最近少量完整消息并截断单条超大内容。"""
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

        # 单条消息硬截断上限（防止单条巨型输出导致仍超窗）
        per_msg_char_cap = max(400, self.max_context_tokens // 2)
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
        rebuilt.extend(trimmed_tail)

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

        # Level 1: 零成本微压缩（清理旧的冗长 tool result）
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

        # Level 3: 极端兜底（如单条输出过大或无法切分消息时）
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
        """
        将消息列表中的旧消息压缩为摘要。

        保留最近 `keep_recent_messages` 条消息不变，
        其余消息交给 LLM 生成结构化摘要。

        返回:
            (rebuilt_messages, compression_count)
        """
        # 分离 system message（始终保留）
        system_msg = messages[0] if messages and messages[0]["role"] == "system" else None
        
        # 没有系统prompt的情况下 （本项目里强制设置了初始的system prompt 不会发生）但是有考虑到修改prompt的情况 
        # 即使没有system prompt agent也可以正常运行
        body_messages = messages[1:] if system_msg else messages

        if len(body_messages) <= self.keep_recent_messages:
            return messages, self.compression_count

        # 分离要压缩的上下文old_messages与保留的上下文recent_messages
        # 保护 assistant(tool_calls) 与其后续 tool 结果不被切分拆散
        split_point = len(body_messages) - self.keep_recent_messages
        while split_point > 0 and body_messages[split_point].get("role") == "tool":
            split_point -= 1
        if split_point <= 0:
            return messages, self.compression_count

        old_messages = body_messages[:split_point]
        recent_messages = body_messages[split_point:]

        
        #清楚之前添加的伪对话
        clean_old_message = []
        for msg in old_messages:
            content = msg.get("content","")
            if isinstance(content, str):
                if "[系统自动提示:" in content or "[系统自动回复:" in content:
                    continue
            clean_old_message.append(msg)
        
    
        # 生成本次压缩摘要
        new_summary = self._generate_summary(
            clean_old_message,
            previous_summary = self._current_summary
        )
        self._current_summary = new_summary
        self.compression_count += 1

        # 构建伪对话摘要（必须将 new_summary 真正写入上下文）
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
        
        
        # 重组：system + 摘要 + 最近几条
        rebuilt = []
        
        if system_msg:
            rebuilt.append(system_msg)
        
        #memory_node 和 recent_messages均为列表 用extend 添加
        rebuilt.extend(memory_node)
        rebuilt.extend(recent_messages)

        # 压缩后上下文已重塑，重置旧的 API token 计数等待下次 API 响应刷新
        self.last_prompt_tokens = None
        self._last_measured_msg_count = 0

        return rebuilt, self.compression_count

    #调用llm压缩上下文
    def _generate_summary(self, messages: list[dict], previous_summary) -> str:
        """调用 LLM 将一段消息列表压缩为结构化摘要。"""
        # 简化消息格式，只保留 role + content 文本
        simplified = []
        for msg in messages:
            role = msg.get("role", "")
            content = msg.get("content", "")
            if not content:
                continue

            if role == "system":
                simplified.append(f"[系统指令] {content}")
            elif role == "user":
                simplified.append(f"[用户] {content}")
            elif role == "assistant":
                simplified.append(f"[助手] {content}")
            elif role == "tool":
                simplified.append(f"[工具结果] {content}")
            else:
                simplified.append(f"[{role}] {content}")

        conversation_text = "\n\n".join(simplified)

        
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
            
            summary = response.choices[0].message.content 
            return summary.strip()
            
        except Exception as e:
            # 压缩失败时返回占位信息，不阻塞主流程
            return f"(压缩失败: {e})\n已处理 {len(messages)} 条消息。"



 # ------------------- 历史索引与检索召回 ---------------------------#

    def _effective_min_dense_score(self) -> float:
        """按当前嵌入后端选择合理的余弦相似度下限，过滤低相关性噪声。"""
        if self.min_dense_score is not None:
            return self.min_dense_score
        if self.embedder.name == "BgeEmbedder":
            return 0.35
        return 0.05

    def retrieve_from_history(self, user_input: str) -> str:
        """混合检索:稀疏(FTS5)+ 稠密(向量) → RRF 融合(含时间衰减) → 邻居窗口 → LLM 压缩。"""
        # 1) 稀疏路:FTS5 关键词检索
        sparse_hits = self.history_store.search(user_input, limit=self.search_top_k)

        # 2) 稠密路:向量语义检索（带相关性阈值过滤）
        dense_hits: list[dict] = []
        if self.embedder.available():
            try:
                query_vec = self.embedder.embed_query(user_input)
                dense_hits = self.history_store.dense_search(
                    query_vec,
                    top_k=self.embed_top_k,
                    model=self.embedder.name,
                    min_score=self._effective_min_dense_score(),
                )
            except Exception as e:  # noqa: BLE001 — 稠密路失败不阻塞稀疏路
                print(f"[记忆系统] 稠密检索失败,仅用稀疏路: {e}")

        # 3) RRF 融合两路排序(带轻量时间衰减),取 top-N
        fused = self._rrf_fuse(sparse_hits, dense_hits, top_n=self.search_top_k)
        if not fused:
            print("[记忆系统] 历史检索无结果")
            self._recalled_text = ""
            return ""

        print(
            f"[记忆系统] FTS5 命中 {len(sparse_hits)} 条,"
            f"稠密命中 {len(dense_hits)} 条,RRF 融合后 {len(fused)} 条"
        )

        # 4) 取邻居窗口，去重归并
        seen_ids: set[int] = set()
        all_messages: list[dict] = []
        for hit in fused:
            neighbors = self.history_store.get_neighbors(
                hit["id"], window=self.neighbor_window
            )
            for msg in neighbors:
                if msg["id"] not in seen_ids:
                    seen_ids.add(msg["id"])
                    all_messages.append(msg)

        # 按 id 排序保证时间顺序
        all_messages.sort(key=lambda m: m["id"])

        print(f"[记忆系统] 扩展后共 {len(all_messages)} 条上下文")

        # 5) LLM 压缩为结构化摘要(兼作相关性过滤)
        recalled = self._summarize_recalled(all_messages, user_input)

        if (
            not recalled
            or "当前检索记录与问题无实质关联" in recalled
            or recalled.strip() in ("无", "無", "无。", "N/A", "无相关信息")
        ):
            self._recalled_text = ""
            print("[记忆系统] 检索结果与当前问题不相关，跳过注入")
            return ""

        print(f"[记忆系统] 召回内容: {recalled!r}")
        self._recalled_text = recalled
        return recalled

    @staticmethod
    def _recency_weight(created_at: str, decay_lambda: float) -> float:
        """新鲜度因子：0.8 + 0.2 * exp(-λ * age_days)，旧记录保底 0.8，新记录最高 1.0。"""
        if not created_at or decay_lambda <= 0.0:
            return 1.0
        try:
            dt = datetime.strptime(created_at[:19], "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=timezone.utc
            )
            age_days = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 86400.0)
            return 0.8 + 0.2 * math.exp(-decay_lambda * age_days)
        except ValueError:
            return 1.0

    def _rrf_fuse(
        self,
        sparse_hits: list[dict],
        dense_hits: list[dict],
        top_n: int,
    ) -> list[dict]:
        """Reciprocal Rank Fusion + 轻量时间衰减：score = (Σ 1/(k + rank)) * recency_weight。"""
        k = self.rrf_k
        scores: dict[int, float] = {}
        created_map: dict[int, str] = {}
        for rank, hit in enumerate(sparse_hits):
            mid = hit["id"]
            scores[mid] = scores.get(mid, 0.0) + 1.0 / (k + rank + 1)
            if hit.get("created_at"):
                created_map[mid] = hit["created_at"]
        for rank, hit in enumerate(dense_hits):
            mid = hit["id"]
            scores[mid] = scores.get(mid, 0.0) + 1.0 / (k + rank + 1)
            if hit.get("created_at"):
                created_map[mid] = hit["created_at"]

        missing_ids = [mid for mid in scores if mid not in created_map]
        if missing_ids and self.recency_decay_lambda > 0.0:
            created_map.update(self.history_store.get_messages_created_at(missing_ids))

        if self.recency_decay_lambda > 0.0:
            for mid in list(scores.keys()):
                scores[mid] *= self._recency_weight(
                    created_map.get(mid, ""), self.recency_decay_lambda
                )

        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        return [{"id": mid, "score": sc} for mid, sc in ranked[:top_n]]

    def embed_message(self, message_id: int, role: str, content: str) -> None:
        """新消息写入历史后,为其生成向量存库。

        默认只嵌入 user/assistant(避免大段工具输出污染向量空间),
        是否嵌入工具结果由 EMBED_TOOL_RESULTS 决定。
        """
        if not content or not self.embedder.available():
            return
        if role not in ("user", "assistant", "tool"):
            return
        if role == "tool" and not self.embed_tool_results:
            return
        try:
            vec = self.embedder.embed([content])[0]
            self.history_store.save_embedding(
                message_id, vec, model=self.embedder.name
            )
        except Exception as e:  # noqa: BLE001 — 嵌入失败不影响对话主流程
            print(f"[记忆系统] 嵌入失败 (msg {message_id}, role={role}): {e}")

    def _summarize_recalled(self, messages: list[dict], user_input: str) -> str:
        """将召回的原始消息压缩为与当前问题相关的摘要。"""
        # 格式化为文本
        lines = []
        current_session = ""
        for msg in messages:
            sid = msg.get("session_id", "?")
            # 不同 session 之间加分隔
            if sid != current_session:
                current_session = sid
                lines.append(f"\n--- [会话 {sid[:8]}...] ---\n")
            role = msg.get("role", "?")
            content = msg.get("content", "")
            if content:
                tool = msg.get("tool_name")
                tag = f"{role}:{tool}" if tool else role
                created_at = msg.get("created_at") or ""
                prefix = f"{created_at} {tag}" if created_at else tag
                lines.append(f"[{prefix}] {content[:500]}")  # 单条截断防过长
        context_text = "\n".join(lines)
        if len(context_text) > self.max_recall_chars:
            # 优先保留靠后的较新记录，避免召回文本撑爆检索摘要模型
            context_text = "... [更早的历史记录已省略]\n" + context_text[-self.max_recall_chars:]

        try:
            response = self.client.chat.completions.create(
                model=self.retrieval_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                           MEMORY_SEARCH_PROMPT
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"【用户当前问题】{user_input}\n\n"
                            f"【历史对话记录】\n{context_text}"
                        ),
                    },
                ],
            )
            return (response.choices[0].message.content or "").strip()
        except Exception as e:
            # 压缩失败时传报错信息
            return f"(检索压缩失败: {e})\n历史消息 {len(messages)} 条"

   



   

# ------------------------------长期记忆（USER.md）------------------------------#

    def _load_long_term_memory(self, user_md_path: str) -> str:
        """读取 USER.md，文件不存在时自动创建模板。"""
        path = Path(user_md_path)
        if not path.exists():
            atomic_write_text(path, _USER_MD_TEMPLATE, encoding="utf-8")
        return path.read_text(encoding="utf-8")

    def get_long_term_memory(self) -> str:
        """返回长期记忆内容，供 session 启动时一次性注入 system prompt。"""
        return self._long_term_memory
