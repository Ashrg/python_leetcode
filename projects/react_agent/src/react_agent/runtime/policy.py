from __future__ import annotations

import re
import shlex
from enum import Enum
from pathlib import Path
from typing import Callable, Optional, Union

from react_agent.runtime.context import RunContext, ToolCallRequest, ToolDecision
from react_agent.runtime.events import ToolApprovalRequested
from react_agent.tools.tools import (
    EditFile,
    ManageUserMemory,
    Tool,
    ToolRiskLevel,
    WriteFile,
    WriteMemoryTopic,
)


class PermissionMode(str, Enum):
    """工具权限运行模式。"""

    STRICT = "strict"        # 仅 READ_ONLY 自动放行；WRITE_LOCAL 与 EXEC_SHELL 均需人工审批
    AUTO_EDIT = "auto_edit"  # 工作区内读写自动放行；工作区外写入 & 非白名单 bash 需人工审批
    DONT_ASK = "dont_ask"    # CI 无人值守模式：仅放行 READ_ONLY 与极简安全只读 bash，其余直接拒绝绝不等待人工
    YOLO = "yolo"            # 全部自动放行（仅限沙箱/测试环境）


class ApprovalOutcome(str, Enum):
    """人工审批结果。"""

    ALLOW_ONCE = "allow_once"
    ALLOW_SESSION = "allow_session"
    DENY = "deny"


ApprovalHandler = Callable[[ToolCallRequest, Tool], ApprovalOutcome]

# 包含管道/重定向/链式命令/命令替换时禁止走只读白名单，防止绕过审批
_SHELL_COMPOUND_RE = re.compile(r"[|><;&`\n\r]|\$\(")

# AUTO_EDIT 交互模式只读白名单：
# 已移除 find（防止 find . -exec ... + 绕过复合符检测，查找文件由纯 Python glob_files 接管）；
# 保留无复合符的 pytest 以便本地日常开发顺畅运行单测。
DEFAULT_READONLY_BASH_PREFIXES: tuple[str, ...] = (
    "ls",
    "pwd",
    "echo",
    "cat",
    "head",
    "tail",
    "wc",
    "grep",
    "rg",
    "which",
    "stat",
    "file",
    "git status",
    "git diff",
    "git log",
    "git branch",
    "git show",
    "pytest",
    "python3 -m pytest",
    "python -m pytest",
)

# DONT_ASK 无人值守模式专用极简只读白名单：
# 文件读取与检索一律走受沙箱与敏感文件保护的 read_file / glob_files / grep_search，
# 移除 cat/head/tail/grep/rg/ls/git branch 等可越界读宿主机、改分支或带 --pre 执行程序的命令。
STRICT_DONT_ASK_BASH_PREFIXES: tuple[str, ...] = (
    "pwd",
    "echo",
    "git status",
    "git diff",
    "git log",
    "git show",
)

# Git 高危参数黑名单：防止借只读子命令写盘（--output）、越界比较（--no-index）或调外部命令（-c / --ext-diff）
_BLOCKED_GIT_EXACT_FLAGS: frozenset[str] = frozenset(
    {
        "-c",
        "--ext-diff",
        "--textconv",
        "--no-index",
        "--exec-path",
        "--git-dir",
        "--work-tree",
    }
)
_BLOCKED_GIT_PREFIX_FLAGS: tuple[str, ...] = (
    "--output",
    "--config-env",
    "--exec-path=",
    "--git-dir=",
    "--work-tree=",
)
_BLOCKED_GIT_BRANCH_FLAGS: frozenset[str] = frozenset(
    {
        "-d",
        "-D",
        "--delete",
        "-m",
        "-M",
        "--move",
        "-c",
        "-C",
        "--copy",
        "--edit-description",
        "-u",
        "--set-upstream-to",
        "--unset-upstream",
    }
)


def _has_unsafe_readonly_args(tokens: list[str]) -> bool:
    """对命中前缀白名单的命令做二次参数级安全审计，拦截高危开关。"""
    if not tokens:
        return True
    prog = tokens[0]
    if prog == "rg":
        for arg in tokens[1:]:
            if arg == "--pre" or arg.startswith("--pre="):
                return True
    elif prog == "git":
        for arg in tokens[1:]:
            if arg in _BLOCKED_GIT_EXACT_FLAGS or arg.startswith(_BLOCKED_GIT_PREFIX_FLAGS):
                return True
        if len(tokens) >= 2 and tokens[1] == "branch":
            for arg in tokens[2:]:
                if arg in _BLOCKED_GIT_BRANCH_FLAGS or arg.startswith("--set-upstream-to="):
                    return True
    return False


class PermissionPolicy:
    """工具权限分级与 HITL 审批策略引擎。"""

    def __init__(
        self,
        mode: PermissionMode = PermissionMode.AUTO_EDIT,
        workspace_root: Optional[Union[str, Path]] = None,
        approval_handler: Optional[ApprovalHandler] = None,
        readonly_bash_prefixes: tuple[str, ...] = DEFAULT_READONLY_BASH_PREFIXES,
        dont_ask_bash_prefixes: tuple[str, ...] = STRICT_DONT_ASK_BASH_PREFIXES,
    ) -> None:
        self.mode = mode
        self.workspace_root = (
            Path(workspace_root).resolve()
            if workspace_root is not None
            else Path.cwd().resolve()
        )
        self.approval_handler = approval_handler
        self.readonly_bash_prefixes = readonly_bash_prefixes
        self.dont_ask_bash_prefixes = dont_ask_bash_prefixes
        self._session_allowed_tools: set[str] = set()

    def is_safe_readonly_bash(self, command: str, *, strict: bool = False) -> bool:
        """判断一条 bash 命令是否属于单一、无拼接/重定向且无高危参数的只读白名单命令。"""
        cmd = command.strip()
        if not cmd:
            return False
        if _SHELL_COMPOUND_RE.search(cmd):
            return False
        # DONT_ASK 严格模式下同时禁止 $ 环境变量展开探测
        if strict and "$" in cmd:
            return False
        try:
            tokens = shlex.split(cmd)
        except ValueError:
            return False
        if not tokens:
            return False

        prefixes = self.dont_ask_bash_prefixes if strict else self.readonly_bash_prefixes
        matched = any(cmd == prefix or cmd.startswith(prefix + " ") for prefix in prefixes)
        if not matched:
            return False
        if _has_unsafe_readonly_args(tokens):
            return False
        return True

    def is_within_workspace(self, file_path: str) -> bool:
        """判断目标路径是否位于当前工作区内。"""
        if not file_path or not file_path.strip():
            return False
        raw = Path(file_path)
        resolved = (
            (self.workspace_root / raw).resolve()
            if not raw.is_absolute()
            else raw.resolve()
        )
        return resolved.is_relative_to(self.workspace_root)

    def _needs_approval(self, req: ToolCallRequest, tool: Tool) -> bool:
        if self.mode == PermissionMode.YOLO:
            return False
        if tool.risk_level == ToolRiskLevel.READ_ONLY:
            return False
        if (
            tool.risk_level != ToolRiskLevel.EXEC_SHELL
            and tool.name in self._session_allowed_tools
        ):
            return False

        if self.mode == PermissionMode.DONT_ASK:
            if tool.risk_level == ToolRiskLevel.EXEC_SHELL:
                cmd = req.parsed_args.get("command", "")
                if isinstance(cmd, str) and self.is_safe_readonly_bash(cmd, strict=True):
                    return False
            return True

        if self.mode == PermissionMode.AUTO_EDIT:
            if tool.risk_level == ToolRiskLevel.WRITE_LOCAL:
                # 仅放行内置长期记忆工具与内置工作区文件编辑工具，严禁外部 MCPTool 借同名参数绕过审批
                if isinstance(tool, (ManageUserMemory, WriteMemoryTopic)):
                    return False
                if isinstance(tool, (WriteFile, EditFile)):
                    file_path = req.parsed_args.get("file_path")
                    if isinstance(file_path, str) and self.is_within_workspace(file_path):
                        return False
                return True

            if tool.risk_level == ToolRiskLevel.EXEC_SHELL:
                cmd = req.parsed_args.get("command", "")
                if isinstance(cmd, str) and self.is_safe_readonly_bash(cmd):
                    return False
                return True

        # STRICT 模式或未命中的写/执行操作默认需要人工确认
        return True

    def evaluate(self, ctx: RunContext, req: ToolCallRequest, tool: Tool) -> ToolDecision:
        """评估一次工具调用是否放行；如需人工确认则触发审批回调（DONT_ASK 模式下直接拒绝）。"""
        if not self._needs_approval(req, tool):
            return ToolDecision(allow=True)

        if self.mode == PermissionMode.DONT_ASK:
            return ToolDecision(
                allow=False,
                reason=(
                    f"权限策略拒绝（dont_ask 无人值守模式）：工具 '{tool.name}'"
                    f"（风险级别：{tool.risk_level.value}）不在自动放行范围内，已直接拦截。"
                ),
                error_code="policy_denied",
            )

        ctx.emit(
            ToolApprovalRequested(
                step=req.step,
                call_id=req.call_id,
                tool_name=tool.name,
                risk_level=tool.risk_level.value,
                arguments=dict(req.parsed_args),
            )
        )

        if self.approval_handler is None:
            return ToolDecision(
                allow=False,
                reason=(
                    f"权限策略拒绝：工具 '{tool.name}'（风险级别：{tool.risk_level.value}）"
                    "需要人工确认，但当前未配置审批回调。"
                ),
                error_code="policy_denied",
            )

        outcome = self.approval_handler(req, tool)
        if outcome == ApprovalOutcome.ALLOW_ONCE:
            return ToolDecision(allow=True)
        if outcome == ApprovalOutcome.ALLOW_SESSION:
            # EXEC_SHELL（如 bash）每次命令语义完全不同，禁止整会话一刀切盲信，仅降级为单次放行
            if tool.risk_level != ToolRiskLevel.EXEC_SHELL:
                self._session_allowed_tools.add(tool.name)
            return ToolDecision(allow=True)
        return ToolDecision(
            allow=False,
            reason=f"用户拒绝执行工具 '{tool.name}'，请调整方案或向用户确认。",
            error_code="user_denied",
        )
