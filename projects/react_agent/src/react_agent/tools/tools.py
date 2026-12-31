from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import signal
import subprocess
import tempfile
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Optional, Union

from pydantic import BaseModel, Field, ValidationError

from react_agent.tools.file_guard import FileGuard, atomic_write_text

if TYPE_CHECKING:
    from react_agent.memory.long_term import LongTermMemory
    from react_agent.memory.memory_manager import MemoryManager

#BaseModel  pydantic自带的类 用于规范参数的输入格式 运行时自动进行类型检验传入类型
#继承该类同时可以用.model_dump()函数 自动把输出转为dict类型 也有.model_dump_json() .model_dump.scheam() scheam格式可以直接传给llm


class ToolRiskLevel(str, Enum):
    """工具权限风险分级，供 Runtime 权限策略与 HITL 审批使用。"""

    READ_ONLY = "read_only"
    WRITE_LOCAL = "write_local"
    EXEC_SHELL = "exec_shell"


@dataclass(frozen=True)
class ToolResult:
    """结构化工具执行结果，替代基于文本前缀的脆弱错误猜测。"""

    ok: bool
    output: str
    error_code: Optional[str] = None


#继承abc 用于定义所有tools的接口  
class Tool(ABC):

    name: str
    description: str
    params_model: type[BaseModel]
    risk_level: ToolRiskLevel = ToolRiskLevel.READ_ONLY
    concurrent_safe: bool = False

    @abstractmethod  #作用 定义的工具类没有执行函数之间报错
    def execute(self, **kwargs) -> str:
        """执行工具逻辑，返回结果字符串"""
        ...

    def _wrap_str_result(self, output: str) -> ToolResult:
        """将子类返回的字符串包装为结构化 ToolResult，子类可覆写以提供精确状态。"""
        return ToolResult(ok=True, output=output)

    def execute_result(self, **kwargs) -> ToolResult:
        """规范化结构化执行钩子；子类可覆写此方法直接返回 ToolResult(ok, output, error_code)。"""
        res = self.execute(**kwargs)
        if isinstance(res, ToolResult):
            return res
        return self._wrap_str_result(res)

    def _execute_result(self, **kwargs) -> ToolResult:
        """向后兼容钩子，默认转发至 execute_result()，避免子类覆写 execute_result 时被忽略。"""
        return self.execute_result(**kwargs)

    def safe_execute_result(self, raw_args: str | dict[str, Any]) -> ToolResult:
        """安全反序列化并校验参数后执行工具，返回结构化 ToolResult。"""
        if isinstance(raw_args, str):
            try:
                parsed: Any = json.loads(raw_args) if raw_args.strip() else {}
            except json.JSONDecodeError as exc:
                return ToolResult(
                    ok=False,
                    output=f"工具 '{self.name}' 参数 JSON 解析失败：{exc}。请修正后重试。",
                    error_code="json_error",
                )
        elif isinstance(raw_args, dict):
            parsed = raw_args
        else:
            return ToolResult(
                ok=False,
                output=f"工具 '{self.name}' 参数类型错误：期望 JSON 对象。",
                error_code="type_error",
            )

        if not isinstance(parsed, dict):
            return ToolResult(
                ok=False,
                output=f"工具 '{self.name}' 参数必须为 JSON 对象（dict）。",
                error_code="type_error",
            )

        try:
            validated = self.params_model.model_validate(parsed)
        except ValidationError as exc:
            details = "; ".join(
                f"{'.'.join(str(p) for p in err['loc']) or '<root>'}: {err['msg']}"
                for err in exc.errors()
            )
            return ToolResult(
                ok=False,
                output=f"工具 '{self.name}' 参数校验失败：{details}。请修正参数后重试。",
                error_code="validation_error",
            )

        try:
            return self._execute_result(**validated.model_dump())
        except Exception as exc:  # noqa: BLE001 — 工具异常转为可读信息
            return ToolResult(
                ok=False,
                output=f"工具 '{self.name}' 执行出错（{type(exc).__name__}）：{exc}",
                error_code=type(exc).__name__,
            )

    def safe_execute(self, raw_args: str | dict[str, Any]) -> str:
        """安全反序列化并校验参数后执行工具，返回结果字符串（向后兼容接口）。"""
        return self.safe_execute_result(raw_args).output

    def get_openai_schema(self) -> dict[str, Any]:  #可子类继承得到schema格式 传给llm用
        """生成llm格式的function schema"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.params_model.model_json_schema(),
            },
        }


class ReadFileParams(BaseModel):
    """读文件工具的参数"""
    file_path: str = Field(..., description="要读取的文件路径（绝对路径或相对路径）")
    start_line: Optional[int] = Field(
        default=None,
        ge=1,
        description="可选起始行号（从 1 开始，含）；适合分段读取大文件或落盘日志",
    )
    end_line: Optional[int] = Field(
        default=None,
        ge=1,
        description="可选结束行号（从 1 开始，含）；需大于等于 start_line",
    )


class WriteFileParams(BaseModel):
    """写文件工具的参数"""
    file_path: str = Field(..., description="要写入的文件路径（绝对路径或相对路径）")
    content: str = Field(..., description="要写入文件的文本内容")


class EditFileParams(BaseModel):
    """局部编辑文件工具的参数"""
    file_path: str = Field(..., description="要局部编辑的文件路径（绝对路径或相对路径）")
    old_str: str = Field(..., description="文件中待替换的原始文本片段（默认须在文件中唯一匹配）")
    new_str: str = Field(..., description="替换后的新文本片段")
    replace_all: bool = Field(
        default=False,
        description="是否替换文件中所有匹配的 old_str，默认 False（要求唯一匹配）",
    )


class ReadFile(Tool):
    """读取文件内容（支持按行分页）"""

    name = "read_file"
    description = (
        "读取指定路径的文本文件内容，并记录当前文件版本指纹供后续安全写入。\n"
        "读取大文件或落盘日志时，可传 start_line / end_line 按行号分段查看。"
    )
    params_model = ReadFileParams
    risk_level = ToolRiskLevel.READ_ONLY
    concurrent_safe = True

    def __init__(self, guard: FileGuard) -> None:
        self.guard = guard
    
    def execute(
        self,
        file_path: str,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
    ) -> str:
        return self.guard.read(file_path, start_line=start_line, end_line=end_line)

    def execute_result(
        self,
        file_path: str,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
    ) -> ToolResult:
        ok, output, error_code = self.guard.read_result(
            file_path, start_line=start_line, end_line=end_line
        )
        return ToolResult(ok=ok, output=output, error_code=error_code)


class WriteFile(Tool):
    """写入内容到文件"""

    name = "write_file"
    description = (
        "将文本内容写入指定路径的文件（不存在则自动创建）。局部修改已有文件建议优先使用 edit_file。\n"
        "安全规则：修改已有文件前必须先调用 read_file；"
        "若返回写入冲突提示，必须先重新 read_file 获取最新内容并合并后再写入。"
    )
    params_model = WriteFileParams
    risk_level = ToolRiskLevel.WRITE_LOCAL
    concurrent_safe = False

    def __init__(self, guard: FileGuard) -> None:
        self.guard = guard
        
    def execute(self, file_path: str, content: str) -> str:
        return self.guard.write(file_path, content)

    def execute_result(self, file_path: str, content: str) -> ToolResult:
        ok, output, error_code = self.guard.write_result(file_path, content)
        return ToolResult(ok=ok, output=output, error_code=error_code)


class EditFile(Tool):
    """对已有文件执行局部精确替换"""

    name = "edit_file"
    description = (
        "对已有文本文件做局部精确替换（日常修改已有文件优先使用此工具；新建或整份重写用 write_file）。\n"
        "安全规则：编辑前必须先调用 read_file；默认要求 old_str 在文件中唯一匹配，"
        "若匹配多处请补充前后上下文或传 replace_all=True。"
    )
    params_model = EditFileParams
    risk_level = ToolRiskLevel.WRITE_LOCAL
    concurrent_safe = False

    def __init__(self, guard: FileGuard) -> None:
        self.guard = guard

    def execute(
        self,
        file_path: str,
        old_str: str,
        new_str: str,
        replace_all: bool = False,
    ) -> str:
        return self.guard.edit(file_path, old_str, new_str, replace_all=replace_all)

    def execute_result(
        self,
        file_path: str,
        old_str: str,
        new_str: str,
        replace_all: bool = False,
    ) -> ToolResult:
        ok, output, error_code = self.guard.edit_result(
            file_path, old_str, new_str, replace_all=replace_all
        )
        return ToolResult(ok=ok, output=output, error_code=error_code)

# ── 长期记忆工具 ────────────────────────────────────────────────

# USER.md 模板
USER_MD_TEMPLATE = """\
## 用户偏好

- （待 Agent 在对话中发现并记录）

## 项目信息

- （待 Agent 在对话中发现并记录）

## 常用约定

- （待 Agent 在对话中发现并记录）
"""


def _parse_sections(text: str) -> dict[str, str]:
    """按 ## 标题解析 USER.md 为 {节标题: 节内容} 的字典。"""
    sections: dict[str, str] = {}
    # 匹配 ## 标题行，捕获标题和后续内容
    pattern = r"^## (.+)$"
    current_title = None
    current_lines: list[str] = []

    for line in text.split("\n"):
        m = re.match(pattern, line)
        if m:
            if current_title is not None:
                sections[current_title] = "\n".join(current_lines).strip()
            current_title = m.group(1).strip()
            current_lines = []
        elif current_title is not None:
            current_lines.append(line)

    # 最后一个 section
    if current_title is not None:
        sections[current_title] = "\n".join(current_lines).strip()

    return sections


def _sections_to_text(sections: dict[str, str], title_order: list[str]) -> str:
    """将章节字典按顺序拼回 Markdown 文本。"""
    lines: list[str] = []
    for title in title_order:
        if title in sections:
            lines.append(f"## {title}\n\n{sections[title]}")
    return "\n\n".join(lines).strip() + "\n"


class ManageUserMemoryParams(BaseModel):
    """管理用户长期记忆的参数"""

    action: str = Field(
        ...,
        description=(
            "操作类型："
            "'add' — 追加信息到指定章节末尾；"
            "'update_section' — 用新内容替换整个章节；"
            "'remove_section' — 删除指定章节"
        ),
    )
    section: str = Field(
        ...,
        description="目标章节名称，如'用户偏好'、'项目信息'、'常用约定'",
    )
    content: str = Field(
        default="",
        description="操作内容。add 时为要追加的文本,update_section 时为该节新内容,remove 时忽略",
    )


class ManageUserMemory(Tool):
    """管理长期记忆文件 USER.md"""

    name = "manage_user_memory"
    description = (
        "管理用户长期记忆(memory/USER.md)。"
        "当你发现值得跨会话保留的长期信息时使用此工具：\n"
        "- 用户明确表达了偏好、习惯、个人风格\n"
        "- 用户告知了重要的项目路径、配置、架构信息\n"
        "- 用户要求你记住某些内容\n"
        "操作说明：\n"
        "- 'add'：在指定章节末尾追加新条目，不改动已有内容\n"
        "- 'update_section'：用新内容完全替换指定章节\n"
        "- 'remove_section'：删除整个章节\n"
        "章节包括：'用户偏好'、'项目信息'、'常用约定'"
    )
    params_model = ManageUserMemoryParams
    risk_level = ToolRiskLevel.WRITE_LOCAL
    concurrent_safe = False

    def __init__(self, user_md_path: str = "./memory/USER.md") -> None:
        self.user_md_path = Path(user_md_path)

    def execute(self, action: str, section: str, content: str = "") -> str:
        path = self.user_md_path
        lock_dir = Path(tempfile.gettempdir()) / "agent_locks"
        lock_dir.mkdir(parents=True, exist_ok=True)
        key = hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()[:16]
        lock_path = lock_dir / f"{key}.lock"

        with open(lock_path, "a", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_EX)
            try:
                # 文件不存在时自动创建
                if not path.exists():
                    atomic_write_text(path, USER_MD_TEMPLATE, encoding="utf-8")

                text = path.read_text(encoding="utf-8")
                sections = _parse_sections(text)

                if action == "add":
                    if section not in sections:
                        return f"章节 '{section}' 不存在。可用章节：{list(sections.keys())}"
                    new_item = content.strip()
                    if not new_item:
                        return "追加内容不能为空。"

                    def _normalize_line(line: str) -> str:
                        s = line.strip()
                        if s.startswith(("- ", "* ")):
                            s = s[2:].strip()
                        return s

                    existing_lines = [
                        ln for ln in sections[section].splitlines()
                        if ln.strip() and ln.strip() != "- （待 Agent 在对话中发现并记录）"
                    ]
                    existing_norm = {_normalize_line(ln) for ln in existing_lines}

                    added_lines: list[str] = []
                    for raw_ln in new_item.splitlines():
                        stripped = raw_ln.strip()
                        if not stripped:
                            continue
                        norm = _normalize_line(stripped)
                        if norm in existing_norm:
                            continue
                        existing_norm.add(norm)
                        formatted = stripped if stripped.startswith(("- ", "* ")) else f"- {stripped}"
                        added_lines.append(formatted)

                    if not added_lines:
                        return f"USER.md 中章节 '{section}' 已包含相同内容，无需重复添加。"

                    sections[section] = "\n".join(existing_lines + added_lines)

                elif action == "update_section":
                    sections[section] = content.strip()

                elif action == "remove_section":
                    if section in sections:
                        del sections[section]
                    else:
                        return f"章节 '{section}' 不存在。"

                else:
                    return f"未知操作 '{action}'，支持：add, update_section, remove_section"

                # 按原有顺序写回
                title_order = list(sections.keys())
                new_text = _sections_to_text(sections, title_order)
                atomic_write_text(path, new_text, encoding="utf-8")
            finally:
                fcntl.flock(lock_file, fcntl.LOCK_UN)

        return f"USER.md 已更新（action={action}, section='{section}'）"

    def _wrap_str_result(self, output: str) -> ToolResult:
        ok = output.startswith("USER.md 已更新") or "已包含相同内容" in output
        return ToolResult(ok=ok, output=output, error_code=None if ok else "memory_update_error")


# ── 长期记忆主题工具（topics/*.md 按需冷加载）──────────────────


class ReadMemoryTopicParams(BaseModel):
    """按需读取长期记忆主题文件的参数"""

    topic: str = Field(..., description="主题名称（不含 .md 后缀），例如 'architecture'、'deploy'")


class ReadMemoryTopic(Tool):
    """按需读取 memory/topics/*.md 中的详细长期记忆主题"""

    name = "read_memory_topic"
    description = (
        "按需读取长期记忆主题文件（memory/topics/<topic>.md）。"
        "当系统提示中的长期记忆索引列出了相关主题名，且你需要了解该主题细节时调用。"
    )
    params_model = ReadMemoryTopicParams
    risk_level = ToolRiskLevel.READ_ONLY
    concurrent_safe = True

    def __init__(self, long_term: LongTermMemory) -> None:
        self.long_term = long_term

    def execute_result(self, topic: str) -> ToolResult:
        try:
            text = self.long_term.read_topic(topic)
        except ValueError as exc:
            return ToolResult(ok=False, output=f"错误：{exc}", error_code="invalid_topic")
        if text.startswith("未找到主题"):
            return ToolResult(ok=False, output=f"错误：{text}", error_code="not_found")
        return ToolResult(ok=True, output=text)

    def execute(self, topic: str) -> str:
        return self.execute_result(topic).output


class WriteMemoryTopicParams(BaseModel):
    """写入或追加长期记忆主题文件的参数"""

    topic: str = Field(..., description="主题名称（不含 .md 后缀），仅支持中英文、数字、下划线或短横线")
    content: str = Field(..., description="要写入该主题的 Markdown 内容")
    mode: str = Field(
        default="append",
        description="写入模式：'append'（默认，追加到末尾）或 'replace'（整体替换）",
    )


class WriteMemoryTopic(Tool):
    """写入长期记忆主题文件 memory/topics/<topic>.md"""

    name = "write_memory_topic"
    description = (
        "将详细的项目架构、部署规范、排查经验等冷记忆写入 memory/topics/<topic>.md，"
        "避免把大段细节常驻在 MEMORY.md / system prompt 中。"
    )
    params_model = WriteMemoryTopicParams
    risk_level = ToolRiskLevel.WRITE_LOCAL
    concurrent_safe = False

    def __init__(self, long_term: LongTermMemory) -> None:
        self.long_term = long_term

    def execute_result(self, topic: str, content: str, mode: str = "append") -> ToolResult:
        try:
            msg = self.long_term.write_topic(topic, content, mode=mode)
        except ValueError as exc:
            return ToolResult(ok=False, output=f"错误：{exc}", error_code="invalid_topic")
        if msg.startswith(("写入内容不能为空", "未知写入模式")):
            return ToolResult(ok=False, output=f"错误：{msg}", error_code="invalid_args")
        return ToolResult(ok=True, output=msg)

    def execute(self, topic: str, content: str, mode: str = "append") -> str:
        return self.execute_result(topic, content, mode=mode).output


# ── 历史对话检索工具 ────────────────────────────────────────────


class SearchHistoryParams(BaseModel):
    """检索历史对话工具的参数"""

    query: str = Field(
        ...,
        description="用于检索历史对话的关键词或自然语言问题，例如'之前配置了什么端口'、'上次修改的接口方案'",
    )
    include_current_session: bool = Field(
        default=False,
        description=(
            "是否包含当前会话记录；默认 False 仅检索历史跨会话（避免召回刚说过的话）。"
            "仅当需要回查当前会话中早已被微压缩归档的工具输出或旧对话时设为 True。"
        ),
    )


class SearchHistory(Tool):
    """按需检索历史对话记录（混合检索 + LLM 相关性筛选与摘要）"""

    name = "search_history"
    description = (
        "从历史对话数据库（默认跨会话排除当前会话）中检索与查询相关的过往记录并返回整理后的摘要。\n"
        "何时调用：\n"
        "- 用户提到之前做过的事、上次的讨论、历史配置或旧决策，且当前上下文中找不到\n"
        "- 需要回查当前会话中已被微压缩归档的旧工具输出（此时请传 include_current_session=True）\n"
        "何时不要调用：\n"
        "- 全新话题、通用知识问答、或信息已经在当前对话上下文中时无需调用"
    )
    params_model = SearchHistoryParams
    risk_level = ToolRiskLevel.READ_ONLY
    concurrent_safe = True

    def __init__(
        self,
        memory: MemoryManager,
        current_session_id_getter: Optional[Callable[[], str]] = None,
    ) -> None:
        self.memory = memory
        self._current_session_id_getter = current_session_id_getter

    def execute(self, query: str, include_current_session: bool = False) -> str:
        cleaned = query.strip()
        if not cleaned:
            return "查询内容不能为空。"
        if self.memory.history_store.message_count() == 0:
            return "历史对话记录为空，暂无可检索的内容。"

        exclude_sid: Optional[str] = None
        if not include_current_session and self._current_session_id_getter is not None:
            sid = self._current_session_id_getter()
            if sid:
                exclude_sid = sid

        recalled = self.memory.retrieve_from_history(
            cleaned, exclude_session_id=exclude_sid
        )
        if not recalled:
            return "未在历史对话中检索到与该查询实质相关的记录。"
        return recalled

    def _wrap_str_result(self, output: str) -> ToolResult:
        if output.startswith("查询内容不能为空"):
            return ToolResult(ok=False, output=output, error_code="invalid_args")
        return ToolResult(ok=True, output=output)


# ── Bash 命令执行工具 ───────────────────────────────────────────


_DANGEROUS_BASH_PATTERNS = (
    #rm
    #re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+/(\*|\s|$)"),
    #re.compile(r"\brm\s+-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*\s+/(\*|\s|$)"),
    #上面两个拦不住 rm -rf ~, rm -rf ., rm -rf *
    re.compile(
        r"\brm\b"
        r"(?=[^\n;&|]*(?:-[a-zA-Z]*r|--recursive))"
        r"(?=[^\n;&|]*(?:-[a-zA-Z]*f|--force))"
        r"[^\n;&|]*\s+(?:/\*?|~(?:/\*?)?|\$HOME(?:/\*?)?|\.{1,2}/?|\*)(?=\s|$|[;&|])"
    ),
    #fork炸弹
    re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"),
    #格式化硬盘
    re.compile(r"\bmkfs(\.[a-z0-9]+)?\b"),
    #dd of=/dev/... 硬盘覆写
    re.compile(r"\bdd\b.*\bof=/dev/"),
    
)


class BashParams(BaseModel):
    """执行 Bash 命令的参数"""

    command: str = Field(..., description="要执行的 bash 命令")
    timeout: int = Field(
        default=30,
        ge=1,
        le=300,
        description="命令超时时间（秒），默认 30 秒，最大 300 秒",
    )
    cwd: Optional[str] = Field(
        default=None,
        description="可选的工作目录路径，不传则使用默认工作目录",
    )


class BashTool(Tool):
    """执行本地 Bash 命令并返回标准输出、标准错误和退出码"""

    name = "bash"
    description = (
        "在本地执行 bash 命令并返回退出码、stdout 与 stderr。\n"
        "适用场景：查看目录结构、运行测试、执行脚本、检查 git 状态、搜索代码等。\n"
        "注意：默认超时 30 秒，过长输出会被自动截断；请谨慎执行具有破坏性的命令。"
    )
    params_model = BashParams
    risk_level = ToolRiskLevel.EXEC_SHELL
    concurrent_safe = False

    def __init__(
        self,
        default_cwd: Optional[str] = None,
        max_output_chars: int = 10000,
        scrub_env: bool = True,
        workspace_root: Optional[Union[str, Path]] = None,
    ) -> None:
        self.default_cwd = default_cwd
        self.max_output_chars = max(200, max_output_chars)
        self.scrub_env = scrub_env
        self.workspace_root: Optional[Path] = (
            Path(workspace_root).resolve() if workspace_root is not None else None
        )

    def _truncate(self, text: str) -> str:
        if len(text) <= self.max_output_chars:
            return text
        omitted = len(text) - self.max_output_chars
        head_len = int(self.max_output_chars * 0.6)
        tail_len = self.max_output_chars - head_len
        if tail_len <= 0:
            return (
                f"{text[:self.max_output_chars]}\n"
                f"... [输出过长，已截断，省略 {omitted} 字符]"
            )
        return (
            f"{text[:head_len]}\n"
            f"... [输出过长，已截断，省略 {omitted} 字符] ...\n"
            f"{text[-tail_len:]}"
        )

    def execute(
        self,
        command: str,
        timeout: int = 30,
        cwd: Optional[str] = None,
    ) -> str:
        cmd = command.strip()
        if not cmd:
            return "错误：命令不能为空。"

        for pattern in _DANGEROUS_BASH_PATTERNS:
            if pattern.search(cmd):
                return f"安全拦截：拒绝执行高危命令 `{cmd}`。"

        work_dir = cwd if cwd is not None else self.default_cwd
        if work_dir is not None:
            raw_dir = Path(work_dir)
            if self.workspace_root is not None and not raw_dir.is_absolute():
                dir_path = (self.workspace_root / raw_dir).resolve()
            else:
                dir_path = raw_dir.resolve()
            if self.workspace_root is not None and not dir_path.is_relative_to(self.workspace_root):
                return f"安全拦截：工作目录 '{work_dir}' 超出工作区沙箱范围 ({self.workspace_root})。"
            if not dir_path.exists() or not dir_path.is_dir():
                return f"错误：工作目录不存在或不是目录：{work_dir}"
            work_dir = str(dir_path)

        # 环境变量脱敏：默认剥离 *_KEY / *_TOKEN / *_SECRET / OPENAI_* 等敏感凭证
        proc_env = None
        if self.scrub_env:
            from react_agent.tools.mcp_client import build_sanitized_env

            proc_env = build_sanitized_env()

        # 使用独立进程组（start_new_session=True），超时时连同子进程树一起清理，杜绝孤儿进程
        proc = subprocess.Popen(
            ["bash", "-c", cmd],
            cwd=work_dir,
            env=proc_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            start_new_session=True,
        )
        def _terminate_pgroup() -> None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                proc.wait(timeout=1.5)
                return
            except subprocess.TimeoutExpired:
                pass
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                proc.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                pass

        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            # start_new_session=True 下子进程自身就是进程组组长（PGID == proc.pid），
            # 直接用 proc.pid 可避免组长先退出时 getpgid() 抛 ProcessLookupError 而漏杀孙进程。
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                stdout, stderr = proc.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                try:
                    stdout, stderr = proc.communicate(timeout=2)
                except subprocess.TimeoutExpired:
                    # 防止脱离进程组的孙进程继承管道导致永久阻塞
                    stdout, stderr = "", ""
                    for pipe in (proc.stdout, proc.stderr):
                        if pipe is not None:
                            try:
                                pipe.close()
                            except OSError:
                                pass
                    proc.poll()

            parts = [f"错误：命令执行超时（>{timeout}s），已终止进程组。"]
            out = stdout or ""
            err = stderr or ""
            if out.strip():
                parts.append(f"stdout (部分):\n{self._truncate(out.rstrip())}")
            if err.strip():
                parts.append(f"stderr (部分):\n{self._truncate(err.rstrip())}")
            return "\n".join(parts)
        except BaseException:
            _terminate_pgroup()
            for pipe in (proc.stdout, proc.stderr):
                if pipe is not None:
                    try:
                        pipe.close()
                    except OSError:
                        pass
            raise

        parts = [f"exit_code: {proc.returncode}"]
        stdout = stdout or ""
        stderr = stderr or ""
        if stdout.strip():
            parts.append(f"stdout:\n{self._truncate(stdout.rstrip())}")
        if stderr.strip():
            parts.append(f"stderr:\n{self._truncate(stderr.rstrip())}")
        if not stdout.strip() and not stderr.strip():
            parts.append("(无输出)")
        return "\n".join(parts)

    def _wrap_str_result(self, output: str) -> ToolResult:
        stripped = output.strip()
        if stripped.startswith("安全拦截："):
            return ToolResult(ok=False, output=output, error_code="blocked")
        if stripped.startswith("错误：命令执行超时"):
            return ToolResult(ok=False, output=output, error_code="timeout")
        if stripped.startswith("错误："):
            return ToolResult(ok=False, output=output, error_code="bash_error")
        if stripped.startswith("exit_code:"):
            first_line = stripped.splitlines()[0]
            code_str = first_line.split(":", 1)[1].strip()
            if code_str != "0":
                return ToolResult(ok=False, output=output, error_code=f"exit_{code_str}")
        return ToolResult(ok=True, output=output)



