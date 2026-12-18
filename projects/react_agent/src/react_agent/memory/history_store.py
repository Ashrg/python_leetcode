"""
历史消息存储层 — SQLite + FTS5 全文检索

通过 FTS5 虚拟表支持消息级全文搜索。

中文分词使用 jieba，写入时切分存入 content_segmented，
搜索时对查询词同样切分后再做 FTS5 匹配。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional

import jieba
import numpy as np

_STOPWORDS = frozenset({
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一",
    "上", "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看",
    "好", "自己", "这", "那", "吗", "呢", "吧", "啊", "哦", "嗯", "请", "帮",
    "把", "被", "怎么", "什么", "哪里", "之前", "那个",
})

# ── 建表 DDL ─────────────────────────────────────────────────────

_DDL = """
CREATE TABLE IF NOT EXISTS messages (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id        TEXT NOT NULL,
    role              TEXT NOT NULL,
    content           TEXT NOT NULL,
    content_segmented TEXT NOT NULL DEFAULT '',
    tool_name         TEXT,
    tool_call_id      TEXT,
    tool_calls_json   TEXT,
    is_archived       INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 关键复合索引：加速邻居查询、时间排序与会话恢复
CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id, id);
CREATE INDEX IF NOT EXISTS idx_messages_created_at ON messages(created_at);

-- 稠密向量(语义检索):每条被嵌入消息一个向量,BLOB 存 float32 bytes
CREATE TABLE IF NOT EXISTS message_embeddings (
    message_id  INTEGER PRIMARY KEY REFERENCES messages(id),
    model       TEXT NOT NULL,
    dim         INTEGER NOT NULL,
    embedding   BLOB NOT NULL
);

-- FTS5 独立表：索引分词后的 content_segmented
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
    content_segmented,
    content = 'messages',
    content_rowid = 'id'
);

-- INSERT 触发器：自动写入分词后的内容到 FTS 索引
CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
    INSERT INTO messages_fts(rowid, content_segmented) 
    VALUES (new.id, new.content_segmented);
END;

-- DELETE 触发器：自动从 FTS 索引删除
CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, content_segmented) 
    VALUES ('delete', old.id, old.content_segmented);
END;
"""


class HistoryStore:
    """SQLite + FTS5 历史消息存储（jieba 中文分词）。"""

    def __init__(self, db_path: str) -> None:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        #连接表
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        # 迁移清理：旧版 messages_ad 触发器存在列名笔误，先删再重建
        self._conn.execute("DROP TRIGGER IF EXISTS messages_ad;")
        self._conn.executescript(_DDL)
        self._migrate_schema()
        self._conn.commit()
        self._embedding_cache: dict[tuple[Optional[str], Optional[int]], dict[int, np.ndarray]] = {}

    def _migrate_schema(self) -> None:
        """向后兼容迁移旧库：补齐新增列与索引。"""
        cols = {
            row["name"]
            for row in self._conn.execute("PRAGMA table_info(messages)").fetchall()
        }
        migrations = (
            ("tool_call_id", "ALTER TABLE messages ADD COLUMN tool_call_id TEXT"),
            ("tool_calls_json", "ALTER TABLE messages ADD COLUMN tool_calls_json TEXT"),
            (
                "is_archived",
                "ALTER TABLE messages ADD COLUMN is_archived INTEGER NOT NULL DEFAULT 0",
            ),
        )
        for col_name, ddl in migrations:
            if col_name not in cols:
                self._conn.execute(ddl)

    # ---- 中文分词 ----

    @staticmethod
    def segment(text: str) -> str:
        """用 jieba 对文本做中文分词，空格连接后供 FTS5 索引/检索。"""
        if not text:
            return ""
        return " ".join(jieba.cut(text))

    # ---- 写入 ----

    def insert(
        self,
        session_id: str,
        role: str,
        content: str,
        tool_name: Optional[str] = None,
        tool_call_id: Optional[str] = None,
        tool_calls_json: Optional[str] = None,
    ) -> int:
        """插入一条消息，返回主键自增id。content_segmented 自动分词。"""
        segmented = self.segment(content)
        cur = self._conn.execute(
            "INSERT INTO messages "
            "(session_id, role, content, content_segmented, tool_name, tool_call_id, tool_calls_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session_id, role, content, segmented, tool_name, tool_call_id, tool_calls_json),
        )
        self._conn.commit()
        return cur.lastrowid

    def get_messages_created_at(self, message_ids: list[int]) -> dict[int, str]:
        """批量查询消息创建时间，用于检索结果时间衰减加权。"""
        if not message_ids:
            return {}
        placeholders = ",".join("?" for _ in message_ids)
        rows = self._conn.execute(
            f"SELECT id, created_at FROM messages WHERE id IN ({placeholders})",
            message_ids,
        ).fetchall()
        return {int(r["id"]): str(r["created_at"] or "") for r in rows}

    # --- 全文搜索 ----

    def search(self, query: str, limit: int = 10) -> list[dict]:
        """FTS5 全文搜索（中文分词 + 短语匹配）。

        对查询词先做 jieba 分词，再用双引号短语匹配，
        让 FTS5 按切好的 token 做精确检索。
        """
        # 对搜索消息进行分词并过滤停用词
        segmented = self.segment(query)
        raw_tokens = [t.strip() for t in segmented.split() if t.strip()]
        valid = [t for t in raw_tokens if t.lower() not in _STOPWORDS]
        multi_char = [t for t in valid if len(t) > 1]
        # 优先使用多字词；若无多字词，兜底保留中文单字
        tokens = multi_char if multi_char else [
            t for t in valid if len(t) == 1 and "\u4e00" <= t <= "\u9fff"
        ]
        if not tokens:
            return []

        match_str = " OR ".join('"' + t.replace('"', '""') + '"' for t in tokens)        
        try:
            rows = self._conn.execute(
                """
                SELECT m.id, m.session_id, m.role, m.content, m.tool_name, m.created_at,
                       rank
                FROM messages_fts 
                JOIN messages m ON m.id = messages_fts.rowid
                WHERE messages_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (match_str, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            return []
        return [dict(r) for r in rows]

    # ---- 邻居消息 ----

    def get_neighbors(self, message_id: int, window: int = 5) -> list[dict]:
        """取指定消息前后各 window 条消息（同一 session 内）。"""
        row = self._conn.execute(
            "SELECT* FROM messages WHERE id = ?", (message_id,)
        ).fetchone()
        if not row:
            return []

        session_id = row["session_id"]

        # 前 window 条（id 更小）
        before = self._conn.execute(
            """
            SELECT * FROM messages
            WHERE session_id = ? AND id < ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, message_id, window),
        ).fetchall()

        # 后 window 条（id 更大）
        after = self._conn.execute(
            """
            SELECT * FROM messages
            WHERE session_id = ? AND id > ?
            ORDER BY id ASC
            LIMIT ?
            """,
            (session_id, message_id, window),
        ).fetchall()

        # 按 id 升序合并：before 倒序 + 当前 + after
        result = list(reversed([dict(r) for r in before]))
        result.append(dict(row))
        result.extend([dict(r) for r in after])
        return result


    
    # ---- 稠密向量存取(语义检索)----

    def save_embedding(self, message_id: int, vec: np.ndarray, model: str) -> None:
        """保存一条消息的向量(BLOB = float32 bytes),重复写入覆盖，并增量更新内存缓存。"""
        arr = np.asarray(vec, dtype=np.float32).reshape(-1)
        arr_dim = int(arr.shape[0])
        self._conn.execute(
            "INSERT INTO message_embeddings (message_id, model, dim, embedding) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT(message_id) DO UPDATE SET model=excluded.model, "
            "dim=excluded.dim, embedding=excluded.embedding",
            (message_id, model, arr_dim, arr.tobytes()),
        )
        self._conn.commit()
        # 增量更新已加载的缓存分片，避免清空全表缓存
        for (cached_model, cached_dim), cache in self._embedding_cache.items():
            model_ok = cached_model is None or cached_model == model
            dim_ok = cached_dim is None or cached_dim == arr_dim
            if model_ok and dim_ok:
                cache[message_id] = arr.copy()
            else:
                cache.pop(message_id, None)

    def get_embedding_map(
        self, model: Optional[str] = None, dim: Optional[int] = None
    ) -> dict[int, np.ndarray]:
        """按可选 (model, dim) 过滤并加载向量 {message_id: vec}，结果缓存。"""
        cache_key = (model, dim)
        if cache_key not in self._embedding_cache:
            conditions: list[str] = []
            params: list[object] = []
            if model is not None:
                conditions.append("model = ?")
                params.append(model)
            if dim is not None:
                conditions.append("dim = ?")
                params.append(dim)
            where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            rows = self._conn.execute(
                f"SELECT message_id, dim, embedding FROM message_embeddings {where}",
                params,
            ).fetchall()
            cache: dict[int, np.ndarray] = {}
            for r in rows:
                vec = np.frombuffer(r["embedding"], dtype=np.float32).reshape(-1)
                if dim is not None and vec.shape[0] != dim:
                    continue
                cache[r["message_id"]] = vec
            self._embedding_cache[cache_key] = cache
        return self._embedding_cache[cache_key]

    def get_embedding_model_map(self) -> dict[int, str]:
        """每条向量由哪个后端生成 {message_id: model},用于跨后端回填判断。"""
        rows = self._conn.execute(
            "SELECT message_id, model FROM message_embeddings"
        ).fetchall()
        return {r["message_id"]: r["model"] for r in rows}

    def dense_search(
        self,
        query_vec: np.ndarray,
        top_k: int = 10,
        model: Optional[str] = None,
        min_score: float = 0.0,
    ) -> list[dict]:
        """稠密检索:全表余弦相似度(top-k)。向量应已 L2 归一化,cos = 点积。

        按 (model, dim) 严格隔离，防止跨后端混存导致 np.stack 维度崩溃。
        """
        q = np.asarray(query_vec, dtype=np.float32).reshape(-1)
        if q.size == 0 or float(np.linalg.norm(q)) == 0.0:
            return []

        emap = self.get_embedding_map(model=model, dim=int(q.shape[0]))
        if not emap:
            return []

        ids = np.array(list(emap.keys()), dtype=np.int64)
        mat = np.stack(list(emap.values())).astype(np.float32)  # (n, dim)
        scores = mat @ q

        k = min(top_k, len(ids))
        order = np.argsort(-scores)[:k]
        return [
            {"id": int(ids[i]), "score": float(scores[i])}
            for i in order
            if float(scores[i]) >= min_score
        ]

    def embedding_count(self) -> int:
        """已嵌入消息数。"""
        return self._conn.execute(
            "SELECT COUNT(*) FROM message_embeddings"
        ).fetchone()[0]

    def iter_messages(self, roles: Optional[list[str]] = None) -> list[dict]:
        """按 id 升序返回全部消息(可按角色过滤),供回填/审计使用。"""
        if roles:
            placeholders = ",".join("?" for _ in roles)
            rows = self._conn.execute(
                f"SELECT id, session_id, role, content, tool_name FROM messages "
                f"WHERE role IN ({placeholders}) ORDER BY id",
                roles,
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT id, session_id, role, content, tool_name FROM messages "
                "ORDER BY id"
            ).fetchall()
        return [dict(r) for r in rows]

    # ---- 统计----
    def message_count(self) -> int:
        """返回总消息数。"""
        return self._conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]

    def close(self) -> None:
        """关闭数据库连接。"""
        self._conn.close()