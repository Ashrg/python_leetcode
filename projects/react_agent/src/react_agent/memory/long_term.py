from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from react_agent.tools.file_guard import atomic_write_text

_USER_MD_TEMPLATE = """\
## 用户偏好

- （待 Agent 在对话中发现并记录）

## 项目信息

- （待 Agent 在对话中发现并记录）

## 常用约定

- （待 Agent 在对话中发现并记录）
"""

_MEMORY_MD_TEMPLATE = """\
## 用户偏好与核心索引（常驻热记忆）

- 仅存放高频偏好、关键约束与主题索引；详细背景请拆分至 `topics/*.md`，需要时再调用 `read_memory_topic` 按需加载。
"""

_TOPIC_NAME_RE = re.compile(r"^[a-zA-Z0-9_\-\u4e00-\u9fff]{1,64}$")


def sanitize_topic_name(topic: str) -> str:
    """校验并规范化 topic 名称，防止路径穿越。"""
    cleaned = topic.strip()
    if cleaned.endswith(".md"):
        cleaned = cleaned[:-3].strip()
    if not cleaned or not _TOPIC_NAME_RE.match(cleaned):
        raise ValueError(
            f"非法主题名称 '{topic}'：仅支持 1-64 位中英文、数字、下划线或短横线。"
        )
    return cleaned


class LongTermMemory:
    """Semantic Memory 管理器：支持热索引 `MEMORY.md`（带行数/字数硬上限）+ `topics/*.md` 按需冷加载。"""

    def __init__(
        self,
        user_md_path: str = "./memory/USER.md",
        memory_md_path: Optional[str] = None,
        topics_dir: Optional[str] = None,
        max_hot_lines: int = 200,
        max_hot_chars: int = 4000,
    ) -> None:
        self.user_md_path = Path(user_md_path)
        base_dir = self.user_md_path.parent
        self.memory_md_path = Path(memory_md_path) if memory_md_path else base_dir / "MEMORY.md"
        self.topics_dir = Path(topics_dir) if topics_dir else base_dir / "topics"
        self.max_hot_lines = max(20, int(max_hot_lines))
        self.max_hot_chars = max(400, int(max_hot_chars))
        self._cached_text = self._load()

    def _cap_hot_body(self, body: str) -> str:
        """限制常驻热记忆的行数与字符数，避免长期运行后无限膨胀拖垮 System Prompt Token。"""
        if not body:
            return ""
        truncated = False
        lines = body.splitlines()
        if len(lines) > self.max_hot_lines:
            lines = lines[: self.max_hot_lines]
            truncated = True
        capped = "\n".join(lines)
        if len(capped) > self.max_hot_chars:
            capped = capped[: self.max_hot_chars].rstrip()
            truncated = True
        if truncated:
            capped += (
                f"\n\n[热记忆已达上限（≤{self.max_hot_lines} 行 / ≤{self.max_hot_chars} 字符），"
                "超出部分已截断；请使用 write_memory_topic 将详细背景拆分至 topics/*.md。]"
            )
        return capped

    def _load(self) -> str:
        """加载热记忆：优先 `MEMORY.md`，跳过未修改的空白 `USER.md` 模板，并附带 `topics/*.md` 目录索引。"""
        hot_parts: list[str] = []

        if not self.user_md_path.exists():
            atomic_write_text(self.user_md_path, _USER_MD_TEMPLATE, encoding="utf-8")
        user_text = self.user_md_path.read_text(encoding="utf-8").strip()

        if not self.memory_md_path.exists():
            atomic_write_text(self.memory_md_path, _MEMORY_MD_TEMPLATE, encoding="utf-8")
        memory_text = self.memory_md_path.read_text(encoding="utf-8").strip()

        if memory_text:
            hot_parts.append(memory_text)
        # 仅当 USER.md 写入了实质内容（不再是空白默认模板）或 MEMORY.md 为空时注入，避免双空模板冗余
        if user_text and (user_text != _USER_MD_TEMPLATE.strip() or not memory_text):
            hot_parts.append(user_text)

        parts: list[str] = []
        capped_hot = self._cap_hot_body("\n\n".join(hot_parts))
        if capped_hot:
            parts.append(capped_hot)

        # topics 目录索引始终在截断之后追加，保证不会因热记忆超限而丢失冷记忆入口
        topics = self.list_topics()
        if topics:
            index_lines = ["## 可按需加载的长期记忆主题（topics/*.md）"]
            for name in topics:
                index_lines.append(f"- `{name}`")
            index_lines.append("（如需查看具体主题内容，请调用 `read_memory_topic`。）")
            parts.append("\n".join(index_lines))

        return "\n\n".join(parts)

    def reload(self) -> str:
        """从磁盘重新加载最新长期记忆（供压缩快照刷新等场景按需调用）。"""
        self._cached_text = self._load()
        return self._cached_text

    def get_text(self) -> str:
        """返回已缓存的长期记忆文本（session 内保持稳定以利 KV-Cache 命中）。"""
        return self._cached_text

    # ── Topic 冷记忆按需读写 ───────────────────────────────────

    def list_topics(self) -> list[str]:
        """列出 topics 目录下所有可用主题名（不含 .md 后缀）。"""
        if not self.topics_dir.exists() or not self.topics_dir.is_dir():
            return []
        return sorted(p.stem for p in self.topics_dir.glob("*.md") if p.is_file())

    def read_topic(self, topic: str) -> str:
        """读取指定主题的 Markdown 文件内容。"""
        safe_name = sanitize_topic_name(topic)
        target = self.topics_dir / f"{safe_name}.md"
        if not target.exists():
            available = self.list_topics()
            hint = f"可用主题：{available}" if available else "当前暂无任何主题文件。"
            return f"未找到主题 '{safe_name}'。{hint}"
        return target.read_text(encoding="utf-8")

    def write_topic(self, topic: str, content: str, mode: str = "append") -> str:
        """写入或追加主题记忆文件（原子写入，自动创建目录）。"""
        safe_name = sanitize_topic_name(topic)
        body = content.strip()
        if not body:
            return "写入内容不能为空。"

        target = self.topics_dir / f"{safe_name}.md"
        if mode == "replace" or not target.exists():
            new_text = body + "\n"
        elif mode == "append":
            existing = target.read_text(encoding="utf-8").rstrip()
            new_text = f"{existing}\n\n{body}\n"
        else:
            return f"未知写入模式 '{mode}'，仅支持 'append' 或 'replace'。"

        atomic_write_text(target, new_text, encoding="utf-8")
        return f"已更新长期记忆主题 '{safe_name}'（mode={mode}，路径={target}）。"
