from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Optional

from openai import OpenAI

from react_agent.memory.embedder import EmbeddingProvider, get_embedder
from react_agent.memory.history_store import HistoryStore

logger = logging.getLogger(__name__)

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


class HistoryRetriever:
    """Episodic Memory 检索器：负责 FTS5 + 稠密向量混合检索、时间衰减 RRF 与 LLM 相关性过滤。"""

    def __init__(
        self,
        client: OpenAI,
        history_store: HistoryStore,
        retrieval_model: str,
        search_top_k: int = 10,
        neighbor_window: int = 5,
        embed_cfg: Optional[dict] = None,
        embed_top_k: int = 10,
        rrf_k: int = 60,
        embed_tool_results: bool = False,
        min_dense_score: Optional[float] = None,
        recency_decay_lambda: float = 0.03,
        max_recall_chars: int = 8000,
    ) -> None:
        self.client = client
        self.history_store = history_store
        self.retrieval_model = retrieval_model
        self.search_top_k = search_top_k
        self.neighbor_window = neighbor_window
        self.embed_top_k = embed_top_k
        self.rrf_k = rrf_k
        self.embed_tool_results = embed_tool_results
        self.min_dense_score = min_dense_score
        self.recency_decay_lambda = max(0.0, recency_decay_lambda)
        self.max_recall_chars = max(500, max_recall_chars)

        self.embedder: EmbeddingProvider = get_embedder(embed_cfg)
        docs = [
            m["content"]
            for m in self.history_store.iter_messages(roles=["user", "assistant"])
            if m.get("content")
        ]
        try:
            self.embedder.fit(docs)
        except Exception as exc:  # noqa: BLE001 — fit 失败不阻塞主流程
            logger.warning("嵌入器 fit 失败: %s", exc)

    def _effective_min_dense_score(self) -> float:
        """按当前嵌入后端选择合理的余弦相似度下限，过滤低相关性噪声。"""
        if self.min_dense_score is not None:
            return self.min_dense_score
        if self.embedder.name == "BgeEmbedder":
            return 0.35
        return 0.05

    def retrieve(
        self,
        user_input: str,
        *,
        exclude_session_id: Optional[str] = None,
    ) -> str:
        """混合检索：稀疏(FTS5) + 稠密(向量) → RRF 融合(含时间衰减) → 邻居窗口 → LLM 筛选。"""
        sparse_hits = self.history_store.search(
            user_input,
            limit=self.search_top_k,
            exclude_session_id=exclude_session_id,
        )

        dense_hits: list[dict] = []
        if self.embedder.available():
            try:
                query_vec = self.embedder.embed_query(user_input)
                dense_hits = self.history_store.dense_search(
                    query_vec,
                    top_k=self.embed_top_k,
                    model=self.embedder.name,
                    min_score=self._effective_min_dense_score(),
                    exclude_session_id=exclude_session_id,
                )
            except Exception as exc:  # noqa: BLE001 — 稠密路失败不阻塞稀疏路
                logger.warning("稠密检索失败，仅使用稀疏路: %s", exc)

        fused = self._rrf_fuse(sparse_hits, dense_hits, top_n=self.search_top_k)
        if not fused:
            return ""

        logger.debug(
            "历史检索 FTS5=%d, 稠密=%d, RRF=%d",
            len(sparse_hits),
            len(dense_hits),
            len(fused),
        )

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

        all_messages.sort(key=lambda m: m["id"])
        recalled = self._summarize_recalled(all_messages, user_input)

        if (
            not recalled
            or "当前检索记录与问题无实质关联" in recalled
            or recalled.strip() in ("无", "無", "无。", "N/A", "无相关信息")
        ):
            return ""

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
        """新消息写入历史后为其生成向量存库。"""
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
        except Exception as exc:  # noqa: BLE001 — 嵌入失败不影响对话主流程
            logger.warning("嵌入失败 (msg %d, role=%s): %s", message_id, role, exc)

    def _summarize_recalled(self, messages: list[dict], user_input: str) -> str:
        """将召回的原始消息压缩为与当前问题相关的摘要。"""
        lines = []
        current_session = ""
        for msg in messages:
            sid = msg.get("session_id", "?")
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
                lines.append(f"[{prefix}] {content[:500]}")
        context_text = "\n".join(lines)
        if len(context_text) > self.max_recall_chars:
            context_text = "... [更早的历史记录已省略]\n" + context_text[-self.max_recall_chars:]

        try:
            response = self.client.chat.completions.create(
                model=self.retrieval_model,
                messages=[
                    {"role": "system", "content": MEMORY_SEARCH_PROMPT},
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
        except Exception as exc:  # noqa: BLE001 — 压缩失败返回降级信息
            return f"(检索压缩失败: {exc})\n历史消息 {len(messages)} 条"
