from __future__ import annotations

from react_agent.memory.context_manager import (
    COMPRESSION_SYSTEM_PROMPT,
    ContextManager,
)
from react_agent.memory.long_term import LongTermMemory
from react_agent.memory.retriever import MEMORY_SEARCH_PROMPT, HistoryRetriever
from react_agent.memory.service import MemoryService
from react_agent.memory.types import CompactionReport


class MemoryManager(MemoryService):
    """向后兼容门面：保持旧版 MemoryManager 导入与 API 不变，底层已拆分为三层独立模块。"""


__all__ = [
    "COMPRESSION_SYSTEM_PROMPT",
    "CompactionReport",
    "ContextManager",
    "HistoryRetriever",
    "LongTermMemory",
    "MEMORY_SEARCH_PROMPT",
    "MemoryManager",
    "MemoryService",
]
