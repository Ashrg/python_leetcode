from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence


@dataclass(frozen=True)
class SkillMeta:
    """单个 Skill 的元数据（仅用于启动时索引注入，保持热前缀精简）。"""

    name: str
    description: str
    path: Path


def _parse_frontmatter(text: str, fallback_name: str) -> tuple[str, str, str]:
    """轻量解析 Markdown 顶部 YAML frontmatter（仅依赖标准库），返回 (name, description, body)。"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return fallback_name, "", text.strip()

    end_idx: Optional[int] = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break

    if end_idx is None:
        return fallback_name, "", text.strip()

    meta: dict[str, str] = {}
    for raw in lines[1:end_idx]:
        if ":" not in raw:
            continue
        key, val = raw.split(":", 1)
        k = key.strip().lower()
        v = val.strip().strip('"').strip("'")
        if k in ("name", "description") and v:
            meta[k] = v

    body = "\n".join(lines[end_idx + 1 :]).strip()
    return meta.get("name", fallback_name), meta.get("description", ""), body


class SkillLoader:
    """渐进式 Skills 加载器：启动只暴露 name + description 索引，命中时再按需读取完整 SKILL.md。"""

    def __init__(self, skills_dir: str | Path = "./skills") -> None:
        self.skills_dir = Path(skills_dir)
        self._registry: dict[str, SkillMeta] = {}
        self.refresh()

    def refresh(self) -> list[SkillMeta]:
        """重新扫描 skills_dir/*/SKILL.md 建立内存索引。"""
        registry: dict[str, SkillMeta] = {}
        if self.skills_dir.exists() and self.skills_dir.is_dir():
            for skill_file in sorted(self.skills_dir.glob("*/SKILL.md")):
                if not skill_file.is_file():
                    continue
                try:
                    raw = skill_file.read_text(encoding="utf-8")
                except OSError:
                    continue
                name, desc, _ = _parse_frontmatter(raw, fallback_name=skill_file.parent.name)
                registry[name] = SkillMeta(
                    name=name,
                    description=desc or "(无描述)",
                    path=skill_file,
                )
        self._registry = registry
        return list(self._registry.values())

    def list_skills(self) -> list[SkillMeta]:
        """返回已发现的所有 Skill 元数据列表。"""
        return list(self._registry.values())

    def get_index_prompt(self, *, exclude: Sequence[str] = ()) -> str:
        """生成极简技能目录文本（仅含 name 与 description），可排除已预加载技能。"""
        excluded = {s.strip() for s in exclude if s and s.strip()}
        remaining = [m for m in self._registry.values() if m.name not in excluded]
        if not remaining:
            return ""
        lines = [
            "## 可按需加载的领域技能（Skills）",
            "当用户任务匹配以下任意技能时，请先调用 `load_skill` 读取完整 SOP 再执行：",
        ]
        for meta in remaining:
            lines.append(f"- `{meta.name}`: {meta.description}")
        return "\n".join(lines)

    def get_preloaded_prompt(self, skill_names: Sequence[str]) -> str:
        """确定性预加载指定技能的完整 SOP 正文，适合专项 Worker（如 CI 排障）防模型漏调。"""
        seen: set[str] = set()
        sections: list[str] = []
        for raw_name in skill_names:
            name = raw_name.strip()
            if not name or name in seen:
                continue
            seen.add(name)
            sections.append(self.load_skill(name))
        if not sections:
            return ""
        header = "## 已强制预加载的领域技能规范（必须严格遵循）"
        return header + "\n\n" + "\n\n---\n\n".join(sections)

    def load_skill(self, name: str) -> str:
        """按已注册技能名读取完整 SOP 正文（天然免疫路径穿越）。"""
        key = name.strip()
        if not key or "/" in key or "\\" in key or ".." in key:
            raise ValueError(f"非法技能名称 '{name}'。")
        meta = self._registry.get(key)
        if meta is None:
            available = sorted(self._registry.keys())
            hint = f"可用技能：{available}" if available else "当前未发现任何可用技能。"
            raise KeyError(f"未找到技能 '{key}'。{hint}")
        raw = meta.path.read_text(encoding="utf-8")
        _, _, body = _parse_frontmatter(raw, fallback_name=meta.name)
        return f"# Skill: {meta.name}\n\n{body}"
