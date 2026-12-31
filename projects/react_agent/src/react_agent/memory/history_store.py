"""
历史消息存储层 — SQLite + FTS5 全文检索

通过 FTS5 虚拟表支持消息级全文搜索。

中文分词使用 jieba，写入时切分存入 content_segmented，
搜索时对查询词同样切分后再做 FTS5 匹配。
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import weakref
from pathlib import Path
from typing import Optional

import jieba
import numpy as np

jieba.setLogLevel(logging.WARNING)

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

CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL DEFAULT '',
    model       TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS checkpoints (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT NOT NULL,
    summary         TEXT NOT NULL,
    last_message_id INTEGER NOT NULL DEFAULT 0,
    messages_json   TEXT NOT NULL DEFAULT '[]',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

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
        self._local = threading.local()
        self._all_conns: set[sqlite3.Connection] = set()
        self._conn_finalizers: list[weakref.finalize] = []
        self._write_lock = threading.RLock()
        self._cache_lock = threading.RLock()
        self._embedding_cache: dict[tuple[Optional[str], Optional[int]], dict[int, np.ndarray]] = {}

        conn = self._get_conn()
        with self._write_lock:
            # 迁移清理：旧版 messages_ad 触发器存在列名笔误，先删再重建
            conn.execute("DROP TRIGGER IF EXISTS messages_ad;")
            conn.executescript(_DDL)
            self._migrate_schema(conn)
            self._ensure_indexes(conn)
            conn.commit()

    @staticmethod
    def _close_conn_and_discard(
        conn: sqlite3.Connection,
        all_conns: set[sqlite3.Connection],
        lock: threading.RLock,
    ) -> None:
        with lock:
            all_conns.discard(conn)
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _get_conn(self) -> sqlite3.Connection:
        """按线程懒加载独立 SQLite 连接 + WAL；工作线程退出时自动关闭释放 FD。"""
        conn: Optional[sqlite3.Connection] = getattr(self._local, "conn", None)
        if conn is None:
            # 仍按 threading.local 严格每线程独占连接；check_same_thread=False 仅允许
            # 工作线程退出 finalizer 与主线程 close() 正常关闭而不抛 ProgrammingError 泄漏 FD。
            conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA busy_timeout=5000;")
            self._local.conn = conn
            cur_thread = threading.current_thread()
            with self._write_lock:
                self._all_conns.add(conn)
                if cur_thread is not threading.main_thread():
                    fin = weakref.finalize(
                        cur_thread,
                        self._close_conn_and_discard,
                        conn,
                        self._all_conns,
                        self._write_lock,
                    )
                    self._conn_finalizers = [f for f in self._conn_finalizers if f.alive]
                    self._conn_finalizers.append(fin)
        return conn

    @property
    def _conn(self) -> sqlite3.Connection:
        """兼容旧代码/测试直接访问 store._conn，始终返回当前线程连接。"""
        return self._get_conn()

    def _migrate_schema(self, conn: sqlite3.Connection) -> None:
        """向后兼容迁移旧库：补齐新增列。"""
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(messages)").fetchall()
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
                conn.execute(ddl)

    def _ensure_indexes(self, conn: sqlite3.Connection) -> None:
        """在列迁移完成后创建索引，避免未来对新增列建索引时旧库报错。"""
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id, id);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_created_at ON messages(created_at);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_checkpoints_session_id ON checkpoints(session_id, id);"
        )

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
        with self._write_lock:
            conn = self._get_conn()
            cur = conn.execute(
                "INSERT INTO messages "
                "(session_id, role, content, content_segmented, tool_name, tool_call_id, tool_calls_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (session_id, role, content, segmented, tool_name, tool_call_id, tool_calls_json),
            )
            conn.commit()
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

    def search(
        self,
        query: str,
        limit: int = 10,
        *,
        exclude_session_id: Optional[str] = None,
    ) -> list[dict]:
        """FTS5 全文搜索（中文分词 + 多词 AND 优先回退 OR + 可选排除当前会话）。"""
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

        quoted = ['"' + t.replace('"', '""') + '"' for t in tokens]

        def _run_fts(match_expr: str, row_limit: int) -> list[dict]:
            if exclude_session_id:
                sql = (
                    "SELECT m.id, m.session_id, m.role, m.content, m.tool_name, m.created_at, rank "
                    "FROM messages_fts JOIN messages m ON m.id = messages_fts.rowid "
                    "WHERE messages_fts MATCH ? AND m.session_id != ? "
                    "ORDER BY rank LIMIT ?"
                )
                params: tuple[object, ...] = (match_expr, exclude_session_id, row_limit)
            else:
                sql = (
                    "SELECT m.id, m.session_id, m.role, m.content, m.tool_name, m.created_at, rank "
                    "FROM messages_fts JOIN messages m ON m.id = messages_fts.rowid "
                    "WHERE messages_fts MATCH ? "
                    "ORDER BY rank LIMIT ?"
                )
                params = (match_expr, row_limit)
            try:
                return [dict(r) for r in self._conn.execute(sql, params).fetchall()]
            except sqlite3.OperationalError:
                return []

        # 多词查询先跑高精准 AND，不足时再用 OR 补齐召回（保持 AND 命中优先）
        results: list[dict] = []
        seen_ids: set[int] = set()
        if len(quoted) >= 2:
            and_hits = _run_fts(" AND ".join(quoted), limit)
            for h in and_hits:
                seen_ids.add(int(h["id"]))
                results.append(h)
            if len(results) >= min(3, limit):
                return results[:limit]

        or_hits = _run_fts(" OR ".join(quoted), limit)
        for h in or_hits:
            hid = int(h["id"])
            if hid not in seen_ids:
                seen_ids.add(hid)
                results.append(h)
                if len(results) >= limit:
                    break
        return results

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
        with self._write_lock:
            conn = self._get_conn()
            conn.execute(
                "INSERT INTO message_embeddings (message_id, model, dim, embedding) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(message_id) DO UPDATE SET model=excluded.model, "
                "dim=excluded.dim, embedding=excluded.embedding",
                (message_id, model, arr_dim, arr.tobytes()),
            )
            conn.commit()
        # 增量更新已加载的缓存分片，避免清空全表缓存
        with self._cache_lock:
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
        with self._cache_lock:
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
                rows = self._get_conn().execute(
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

    def get_session_message_ids(self, session_id: str) -> set[int]:
        """返回指定会话的全部消息 ID 集合（走 idx_messages_session_id 索引）。"""
        rows = self._get_conn().execute(
            "SELECT id FROM messages WHERE session_id = ?",
            (session_id,),
        ).fetchall()
        return {int(r["id"]) for r in rows}

    def dense_search(
        self,
        query_vec: np.ndarray,
        top_k: int = 10,
        model: Optional[str] = None,
        min_score: float = 0.0,
        *,
        exclude_session_id: Optional[str] = None,
    ) -> list[dict]:
        """稠密检索:全表余弦相似度(top-k)。向量应已 L2 归一化,cos = 点积。

        按 (model, dim) 严格隔离，防止跨后端混存导致 np.stack 维度崩溃；
        支持 exclude_session_id 排除当前会话，避免把刚说的话排到 Top-1。
        """
        q = np.asarray(query_vec, dtype=np.float32).reshape(-1)
        if q.size == 0 or float(np.linalg.norm(q)) == 0.0:
            return []

        excluded_ids = (
            self.get_session_message_ids(exclude_session_id)
            if exclude_session_id
            else set()
        )

        with self._cache_lock:
            emap = self.get_embedding_map(model=model, dim=int(q.shape[0]))
            if not emap:
                return []
            if excluded_ids:
                pairs = [(mid, vec) for mid, vec in emap.items() if mid not in excluded_ids]
            else:
                pairs = list(emap.items())
            if not pairs:
                return []
            ids = np.array([p[0] for p in pairs], dtype=np.int64)
            mat = np.stack([p[1] for p in pairs]).astype(np.float32)  # (n, dim)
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

    # ---- 会话与断点（Sessions / Checkpoints）----

    def upsert_session(
        self,
        session_id: str,
        title: str = "",
        model: str = "",
    ) -> None:
        """创建或刷新会话元数据。"""
        short_title = title.strip()[:80]
        with self._write_lock:
            conn = self._get_conn()
            conn.execute(
                """
                INSERT INTO sessions (id, title, model, updated_at)
                VALUES (?, ?, ?, datetime('now'))
                ON CONFLICT(id) DO UPDATE SET
                    title = CASE WHEN sessions.title = '' THEN excluded.title ELSE sessions.title END,
                    model = CASE WHEN excluded.model != '' THEN excluded.model ELSE sessions.model END,
                    updated_at = datetime('now')
                """,
                (session_id, short_title, model),
            )
            conn.commit()

    def list_sessions(self, limit: int = 20) -> list[dict]:
        """按最近更新时间倒序列出会话。"""
        rows = self._get_conn().execute(
            "SELECT id, title, model, created_at, updated_at "
            "FROM sessions ORDER BY updated_at DESC, created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_latest_session_id(self) -> Optional[str]:
        """获取最近一次会话 ID（优先查 sessions 表，缺失时回退 messages 表）。"""
        row = self._get_conn().execute(
            "SELECT id FROM sessions ORDER BY updated_at DESC, created_at DESC LIMIT 1"
        ).fetchone()
        if row:
            return str(row["id"])
        msg_row = self._get_conn().execute(
            "SELECT session_id FROM messages ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return str(msg_row["session_id"]) if msg_row else None

    def get_max_message_id(self, session_id: str) -> int:
        """返回指定会话当前最大的 message id（无消息返回 0）。"""
        row = self._get_conn().execute(
            "SELECT COALESCE(MAX(id), 0) AS max_id FROM messages WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return int(row["max_id"]) if row else 0

    def get_session_messages(
        self, session_id: str, after_id: int = 0
    ) -> list[dict]:
        """按 id 升序读取指定会话的消息（可用于断点恢复增量重放）。"""
        rows = self._get_conn().execute(
            """
            SELECT id, session_id, role, content, tool_name,
                   tool_call_id, tool_calls_json, is_archived, created_at
            FROM messages
            WHERE session_id = ? AND id > ?
            ORDER BY id ASC
            """,
            (session_id, after_id),
        ).fetchall()
        return [dict(r) for r in rows]

    def save_checkpoint(
        self,
        session_id: str,
        summary: str,
        last_message_id: int = 0,
        messages_json: str = "[]",
        *,
        keep_latest: int = 5,
    ) -> int:
        """保存一条会话压缩快照（Checkpoint），并按会话自动清理过旧快照防止表体积膨胀。"""
        with self._write_lock:
            conn = self._get_conn()
            cur = conn.execute(
                "INSERT INTO checkpoints (session_id, summary, last_message_id, messages_json) "
                "VALUES (?, ?, ?, ?)",
                (session_id, summary, last_message_id, messages_json),
            )
            cp_id = int(cur.lastrowid)
            if keep_latest > 0:
                conn.execute(
                    """
                    DELETE FROM checkpoints
                    WHERE session_id = ?
                      AND id NOT IN (
                          SELECT id FROM checkpoints
                          WHERE session_id = ?
                          ORDER BY id DESC
                          LIMIT ?
                      )
                    """,
                    (session_id, session_id, keep_latest),
                )
            conn.commit()
            return cp_id

    def get_latest_checkpoint(self, session_id: str) -> Optional[dict]:
        """读取指定会话最新的一条 Checkpoint。"""
        row = self._get_conn().execute(
            """
            SELECT id, session_id, summary, last_message_id, messages_json, created_at
            FROM checkpoints
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (session_id,),
        ).fetchone()
        return dict(row) if row else None

    # ---- 统计----
    def message_count(self) -> int:
        """返回总消息数。"""
        return self._conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]

    def close(self) -> None:
        """关闭所有线程创建的数据库连接并清理 finalizer。"""
        with self._write_lock:
            conns = list(self._all_conns)
            self._all_conns.clear()
            for fin in self._conn_finalizers:
                fin.detach()
            self._conn_finalizers.clear()
        for conn in conns:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        if hasattr(self._local, "conn"):
            del self._local.conn


def db_rows_to_openai_messages(rows: list[dict]) -> list[dict]:
    """将 SQLite messages 行列表还原为 OpenAI API messages 字典列表。"""
    restored: list[dict] = []
    for row in rows:
        role = row.get("role")
        content = row.get("content") or ""
        if role == "assistant":
            tc_raw = row.get("tool_calls_json")
            if tc_raw:
                try:
                    tool_calls = json.loads(tc_raw)
                except (json.JSONDecodeError, TypeError):
                    tool_calls = None
                if tool_calls:
                    restored.append(
                        {
                            "role": "assistant",
                            "content": content or None,
                            "tool_calls": tool_calls,
                        }
                    )
                    continue
            restored.append({"role": "assistant", "content": content})
        elif role == "tool":
            tc_id = row.get("tool_call_id")
            if tc_id:
                restored.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(tc_id),
                        "content": content,
                    }
                )
        elif role in ("user", "system"):
            restored.append({"role": role, "content": content})
    return restored


def repair_orphan_tool_calls(messages: list[dict]) -> list[dict]:
    """修复中断/恢复后的孤儿 tool_call_id 与多余 tool 消息，保证满足 OpenAI 协议配对约束。"""
    repaired: list[dict] = []
    i = 0
    n = len(messages)

    while i < n:
        msg = messages[i]
        role = msg.get("role")

        if role == "tool":
            # 未紧跟在包含对应 tool_calls 的 assistant 后的孤立 tool 消息直接丢弃
            i += 1
            continue

        repaired.append(msg)
        tool_calls = msg.get("tool_calls") if role == "assistant" else None
        if tool_calls and isinstance(tool_calls, list):
            expected_ids: list[str] = []
            for tc in tool_calls:
                if isinstance(tc, dict) and tc.get("id"):
                    expected_ids.append(str(tc["id"]))
            expected_set = set(expected_ids)

            matched: dict[str, dict] = {}
            j = i + 1
            while j < n and messages[j].get("role") == "tool":
                tmsg = messages[j]
                tc_id = str(tmsg.get("tool_call_id") or "")
                if tc_id in expected_set and tc_id not in matched:
                    matched[tc_id] = tmsg
                j += 1

            for tc_id in expected_ids:
                if tc_id in matched:
                    repaired.append(matched[tc_id])
                else:
                    repaired.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc_id,
                            "content": "[系统恢复提示：该工具调用在会话中断时未记录返回结果]",
                        }
                    )
            i = j
            continue

        i += 1

    return repaired