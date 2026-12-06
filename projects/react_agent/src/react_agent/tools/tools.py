import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from react_agent.tools.file_guard import FileGuard

#BaseModel  pydantic自带的类 用于规范参数的输入格式 运行时自动进行类型检验传入类型
#继承该类同时可以用.model_dump()函数 自动把输出转为dict类型 也有.model_dump_json() .model_dump.scheam() scheam格式可以直接传给llm


#继承abc 用于定义所有tools的接口  
class Tool(ABC):

    name: str
    description: str
    params_model: type[BaseModel]

    @abstractmethod  #作用 定义的工具类没有执行函数之间报错
    def execute(self, **kwargs) -> str:
        """执行工具逻辑，返回结果字符串"""
        ...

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


class WriteFileParams(BaseModel):
    """写文件工具的参数"""
    file_path: str = Field(..., description="要写入的文件路径（绝对路径或相对路径）")
    content: str = Field(..., description="要写入文件的文本内容")


class ReadFile(Tool):
    """读取文件内容"""

    name = "read_file"
    description = "读取指定路径的文本文件内容，并记录当前文件版本指纹供后续安全写入。"
    params_model = ReadFileParams

    def __init__(self, guard: FileGuard) -> None:
        self.guard = guard
    
    def execute(self, file_path: str) -> str:
        return self.guard.read(file_path)


class WriteFile(Tool):
    """写入内容到文件"""

    name = "write_file"
    description = (
        "将文本内容写入指定路径的文件（不存在则自动创建）。\n"
        "安全规则：修改已有文件前必须先调用 read_file；"
        "若返回写入冲突提示，必须先重新 read_file 获取最新内容并合并后再写入。"
    )
    params_model = WriteFileParams

    def __init__(self, guard: FileGuard) -> None:
        self.guard = guard
        
    def execute(self, file_path: str, content: str) -> str:
        return self.guard.write(file_path, content)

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

    def __init__(self, user_md_path: str = "./memory/USER.md") -> None:
        self.user_md_path = Path(user_md_path)

    def execute(self, action: str, section: str, content: str = "") -> str:
        path = self.user_md_path

        # 文件不存在时自动创建
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(USER_MD_TEMPLATE, encoding="utf-8")

        text = path.read_text(encoding="utf-8")
        sections = _parse_sections(text)

        if action == "add":
            if section not in sections:
                return f"章节 '{section}' 不存在。可用章节：{list(sections.keys())}"
            if sections[section].endswith("\n"):
                sections[section] += content + "\n"
            else:
                sections[section] += "\n" + content + "\n"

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
        path.write_text(new_text, encoding="utf-8")

        return f"USER.md 已更新（action={action}, section='{section}'）"


