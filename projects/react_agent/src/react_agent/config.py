from __future__ import annotations

import os
from dotenv import load_dotenv

load_dotenv()


def _get_bool(key: str, default: bool) -> bool:
    val = os.getenv(key)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _get_int(key: str, default: int) -> int:
    val = os.getenv(key)
    if val is None or not val.strip():
        return default
    return int(val.strip())


API_KEY: str = os.getenv("OPENAI_API_KEY", "")
BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com")
MODEL_NAME: str = os.getenv("MODEL_NAME", "deepseek-v4-pro")

# ---------- 记忆系统配置: 上下文压缩系统 ------------
MAX_CONTEXT_TOKENS: int = _get_int("MAX_CONTEXT_TOKENS", 4000)
KEEP_RECENT_MESSAGES: int = _get_int("KEEP_RECENT_MESSAGES", 10)
COMPRESSION_MODEL: str = os.getenv("COMPRESSION_MODEL", "deepseek-v4-flash")

# ---------- 记忆系统配置: 历史索引检索系统 ------------
HISTORY_DB_PATH: str = os.getenv("HISTORY_DB_PATH", "./memory/history.db")
SEARCH_TOP_K: int = _get_int("SEARCH_TOP_K", 10)
NEIGHBOR_WINDOW: int = _get_int("NEIGHBOR_WINDOW", 5)
RETRIEVAL_MODEL: str = os.getenv("RETRIEVAL_MODEL", "deepseek-v4-flash")

# ---------- 记忆系统配置: 稠密向量(语义检索)系统 ------------
EMBED_BACKEND: str = os.getenv("EMBED_BACKEND", "auto")
EMBED_MODEL_ID: str = os.getenv("EMBED_MODEL_ID", "AI-ModelScope/bge-small-zh-v1.5")
EMBED_DIM: int = _get_int("EMBED_DIM", 512)
EMBED_MAX_TOKENS: int = _get_int("EMBED_MAX_TOKENS", 512)
EMBED_TOP_K: int = _get_int("EMBED_TOP_K", 10)
RRF_K: int = _get_int("RRF_K", 60)
EMBED_TOOL_RESULTS: bool = _get_bool("EMBED_TOOL_RESULTS", False)

# ---------- 记忆系统配置: 长期记忆 ------------
USER_MD_PATH: str = os.getenv("USER_MD_PATH", "./memory/USER.md")
MEMORY_MD_PATH: str = os.getenv("MEMORY_MD_PATH", "./memory/MEMORY.md")
MEMORY_TOPICS_DIR: str = os.getenv("MEMORY_TOPICS_DIR", "./memory/topics")

# ---------- Skills 与只读探索子 Agent 配置 ------------
SKILLS_DIR: str = os.getenv("SKILLS_DIR", "./skills")
# 留空时默认复用主模型 MODEL_NAME；也可显式指定更轻量的模型（如 deepseek-v4-flash）
EXPLORE_MODEL: str = os.getenv("EXPLORE_MODEL", "")

# ---------- 可观测性与大输出落盘配置 ------------
TRACES_DIR: str = os.getenv("TRACES_DIR", "./traces")
TOOL_OUTPUTS_DIR: str = os.getenv("TOOL_OUTPUTS_DIR", "./memory/tool_outputs")
SPILLOVER_MAX_CHARS: int = _get_int("SPILLOVER_MAX_CHARS", 6000)
