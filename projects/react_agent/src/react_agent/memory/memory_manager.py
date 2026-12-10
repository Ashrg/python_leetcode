from __future__ import annotations

from pathlib import Path
from typing import Optional

from openai import OpenAI

from react_agent.memory.embedder import EmbeddingProvider, get_embedder
from react_agent.memory.history_store import HistoryStore
from react_agent.tools.file_guard import atomic_write_text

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
    ) -> None:

        self.client = client
        self.model_name = model_name
        self.max_context_tokens = max_context_tokens
        self.keep_recent_messages = keep_recent_messages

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


    def should_retrieve(self, user_input: str) -> bool:
        """快速 LLM 判断：当前输入是否需要检索历史记录。"""
        # 没有历史记录时不检索
        if self.history_store.message_count() == 0:
            return False

        try:
            response = self.client.chat.completions.create(
                model=self.retrieval_model,
                messages=[
                    {
                        "role": "system",
                        "content": "你是一个检索判断器。判断用户的问题是否需要检索"
                            "历史对话记录才能准确回答。"
                            "需要查历史的情况：用户提到了之前做过的事、"
                            "要求回忆或延续之前的讨论、引用了不清楚的上下文。"
                            "不需要查历史的情况：新话题、通用知识问答、"
                            "简单的文件操作。"
                            "只回复 yes 或 no，不要解释。",
                    },
                    {"role": "user", "content": f"用户输入：{user_input}\n\n需要检索历史吗？"},
                ],
                max_tokens=100,
            )
            answer = (response.choices[0].message.content or "").strip().lower()
            print(f"[记忆系统] 检索判断: user_input='{user_input[:30]}...' → answer='{answer}'")
            return answer.startswith("yes")
        except Exception:
            # 判断失败时不检索
            return False

    def retrieve_from_history(self, user_input: str) -> str:
        """混合检索:稀疏(FTS5)+ 稠密(向量) → RRF 融合 → 邻居窗口 → LLM 压缩。"""
        # 1) 稀疏路:FTS5 关键词检索
        sparse_hits = self.history_store.search(user_input, limit=self.search_top_k)

        # 2) 稠密路:向量语义检索
        dense_hits: list[dict] = []
        if self.embedder.available():
            try:
                query_vec = self.embedder.embed_query(user_input)
                dense_hits = self.history_store.dense_search(
                    query_vec, top_k=self.embed_top_k, model=self.embedder.name
                )
            except Exception as e:  # noqa: BLE001 — 稠密路失败不阻塞稀疏路
                print(f"[记忆系统] 稠密检索失败,仅用稀疏路: {e}")

        # 3) RRF 融合两路排序,取 top-N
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

    def _rrf_fuse(
        self,
        sparse_hits: list[dict],
        dense_hits: list[dict],
        top_n: int,
    ) -> list[dict]:
        """Reciprocal Rank Fusion:score = Σ 1/(k + rank)。

        只按"两路各自的排名"合并,不需要跨引擎的分数可比性。
        """
        k = self.rrf_k
        scores: dict[int, float] = {}
        for rank, hit in enumerate(sparse_hits):
            scores[hit["id"]] = scores.get(hit["id"], 0.0) + 1.0 / (k + rank + 1)
        for rank, hit in enumerate(dense_hits):
            scores[hit["id"]] = scores.get(hit["id"], 0.0) + 1.0 / (k + rank + 1)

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
