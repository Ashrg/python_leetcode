"""历史消息向量回填脚本。

对 memory/history.db 中已有消息批量计算并写入稠密向量,
供混合检索的稠密路使用。幂等:已存在向量的消息自动跳过。

用法:
    python scripts/embed_reindex.py
"""
import sys
from pathlib import Path

# 让脚本能找到 src 目录下的包
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from react_agent.memory.history_store import HistoryStore            # noqa: E402
from react_agent.memory.embedder import get_embedder                 # noqa: E402
from react_agent.config import (                       # noqa: E402
    HISTORY_DB_PATH, EMBED_BACKEND, EMBED_MODEL_ID, EMBED_DIM,
    EMBED_MAX_TOKENS, EMBED_TOOL_RESULTS,
)


def main() -> None:
    store = HistoryStore(HISTORY_DB_PATH)

    # 1) 构建嵌入器(BGE 优先,失败自动降级 TF-IDF)
    embedder = get_embedder({
        "backend": EMBED_BACKEND,
        "model_id": EMBED_MODEL_ID,
        "dim": EMBED_DIM,
        "max_tokens": EMBED_MAX_TOKENS,
    })
    if not embedder.available():
        print(f"[回填] 嵌入器不可用({embedder.name}),无法回填。")
        store.close()
        return

    # 2) 待回填的消息:user/assistant(以及配置开启时的 tool)
    roles = ["user", "assistant"]
    if EMBED_TOOL_RESULTS:
        roles.append("tool")
    messages = store.iter_messages(roles=roles)

    # 3) TF-IDF 后端需要语料建词表;BGE 后端 fit 为 no-op
    embedder.fit([m["content"] for m in messages if m.get("content")])

    # 4) 已有向量:仅当同一后端生成时才跳过(换后端会重算覆盖)
    existing_models = store.get_embedding_model_map()
    todo = [
        m for m in messages
        if existing_models.get(m["id"]) != embedder.name
    ]

    if not todo:
        print(f"[回填] 无需回填(共 {len(messages)} 条,后端 {embedder.name} 已全部嵌入)。")
        store.close()
        return

    print(f"[回填] 共 {len(messages)} 条候选,待嵌入 {len(todo)} 条,后端 {embedder.name}(dim={embedder.dim})")

    ok = 0
    for m in todo:
        content = m.get("content") or ""
        if not content:
            continue
        try:
            vec = embedder.embed([content])[0]
            store.save_embedding(m["id"], vec, model=embedder.name)
            ok += 1
        except Exception as e:  # noqa: BLE001
            print(f"[回填] 失败 msg={m['id']}: {e}")

    print(f"[回填] 完成:成功 {ok}/{len(todo)},库内向量总数 {store.embedding_count()}。")
    store.close()


if __name__ == "__main__":
    main()
