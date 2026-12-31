from __future__ import annotations

from typing import Optional

from openai import OpenAI

from react_agent.memory.context_manager import ContextManager
from react_agent.memory.history_store import HistoryStore
from react_agent.memory.long_term import LongTermMemory
from react_agent.memory.retriever import HistoryRetriever
from react_agent.memory.types import CompactionReport


class MemoryService:
    """三层记忆门面：统一组装 Working Memory、Episodic Memory 与 Semantic Memory。"""

    def __init__(
        self,
        client: OpenAI,
        model_name: str,
        max_context_tokens: int = 4000,
        keep_recent_messages: int = 10,
        history_db_path: str = "./memory/history.db",
        retrieval_model: Optional[str] = None,
        search_top_k: int = 10,
        neighbor_window: int = 5,
        embed_cfg: Optional[dict] = None,
        embed_top_k: int = 10,
        rrf_k: int = 60,
        embed_tool_results: bool = False,
        user_md_path: str = "./memory/USER.md",
        memory_md_path: Optional[str] = None,
        topics_dir: Optional[str] = None,
        micro_compact_ratio: float = 0.65,
        summary_compact_ratio: float = 0.80,
        emergency_trim_ratio: float = 0.94,
        keep_recent_tool_results: int = 4,
        micro_compact_min_chars: int = 400,
        min_dense_score: Optional[float] = None,
        recency_decay_lambda: float = 0.03,
        max_recall_chars: int = 8000,
        max_hot_lines: int = 200,
        max_hot_chars: int = 4000,
    ) -> None:
        self.client = client
        self.model_name = model_name

        # Layer 1: Working Memory
        self.context = ContextManager(
            client=client,
            model_name=model_name,
            max_context_tokens=max_context_tokens,
            keep_recent_messages=keep_recent_messages,
            micro_compact_ratio=micro_compact_ratio,
            summary_compact_ratio=summary_compact_ratio,
            emergency_trim_ratio=emergency_trim_ratio,
            keep_recent_tool_results=keep_recent_tool_results,
            micro_compact_min_chars=micro_compact_min_chars,
        )

        # Layer 2: Episodic Memory (HistoryStore + Hybrid Retriever)
        self.history_store = HistoryStore(history_db_path)
        self.retriever = HistoryRetriever(
            client=client,
            history_store=self.history_store,
            retrieval_model=retrieval_model or model_name,
            search_top_k=search_top_k,
            neighbor_window=neighbor_window,
            embed_cfg=embed_cfg,
            embed_top_k=embed_top_k,
            rrf_k=rrf_k,
            embed_tool_results=embed_tool_results,
            min_dense_score=min_dense_score,
            recency_decay_lambda=recency_decay_lambda,
            max_recall_chars=max_recall_chars,
        )

        # Layer 3: Semantic Memory (MEMORY.md + topics/*.md, compatible with USER.md)
        self.long_term = LongTermMemory(
            user_md_path=user_md_path,
            memory_md_path=memory_md_path,
            topics_dir=topics_dir,
            max_hot_lines=max_hot_lines,
            max_hot_chars=max_hot_chars,
        )

    # ── 向后兼容属性代理 ───────────────────────────────────────

    @property
    def max_context_tokens(self) -> int:
        return self.context.max_context_tokens

    @property
    def keep_recent_messages(self) -> int:
        return self.context.keep_recent_messages

    @property
    def compression_count(self) -> int:
        return self.context.compression_count

    @property
    def last_prompt_tokens(self) -> Optional[int]:
        return self.context.last_prompt_tokens

    @last_prompt_tokens.setter
    def last_prompt_tokens(self, value: Optional[int]) -> None:
        self.context.last_prompt_tokens = value

    @property
    def _last_measured_msg_count(self) -> int:
        return self.context._last_measured_msg_count

    @_last_measured_msg_count.setter
    def _last_measured_msg_count(self, value: int) -> None:
        self.context._last_measured_msg_count = value

    @property
    def embedder(self):
        return self.retriever.embedder

    # ── Working Memory 委托 ────────────────────────────────────

    def estimate_tokens(self, messages: list[dict]) -> int:
        return self.context.estimate_tokens(messages)

    def update_token_usage(self, prompt_tokens: int, message_count: int = 0) -> None:
        self.context.update_token_usage(prompt_tokens, message_count)

    def current_token_count(self, messages: list[dict]) -> int:
        return self.context.current_token_count(messages)

    def should_compress(self, messages: list[dict]) -> bool:
        return self.context.should_compress(messages)

    def micro_compact_tool_outputs(self, messages: list[dict]) -> tuple[list[dict], int]:
        return self.context.micro_compact_tool_outputs(messages)

    def ensure_within_budget(
        self,
        messages: list[dict],
        *,
        force_summary: bool = False,
    ) -> tuple[list[dict], CompactionReport]:
        return self.context.ensure_within_budget(messages, force_summary=force_summary)

    def compress(self, messages: list[dict]) -> tuple[list[dict], int]:
        return self.context.compress(messages)

    # ── Episodic Memory 委托 ───────────────────────────────────

    def retrieve_from_history(
        self,
        user_input: str,
        *,
        exclude_session_id: Optional[str] = None,
    ) -> str:
        return self.retriever.retrieve(
            user_input, exclude_session_id=exclude_session_id
        )

    def embed_message(self, message_id: int, role: str, content: str) -> None:
        self.retriever.embed_message(message_id, role, content)

    def _rrf_fuse(
        self,
        sparse_hits: list[dict],
        dense_hits: list[dict],
        top_n: int,
    ) -> list[dict]:
        return self.retriever._rrf_fuse(sparse_hits, dense_hits, top_n)

    def _summarize_recalled(self, messages: list[dict], user_input: str) -> str:
        return self.retriever._summarize_recalled(messages, user_input)

    # ── Semantic Memory 委托 ───────────────────────────────────

    def get_long_term_memory(self) -> str:
        return self.long_term.get_text()

    def close(self) -> None:
        self.history_store.close()
