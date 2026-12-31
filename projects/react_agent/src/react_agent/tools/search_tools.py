from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path, PurePosixPath
from typing import Iterable, Optional, Sequence, Union

from pydantic import BaseModel, Field

from react_agent.tools.file_guard import is_sensitive_secret_file
from react_agent.tools.tools import Tool, ToolResult, ToolRiskLevel

DEFAULT_IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".venv",
        "venv",
        "node_modules",
        "dist",
        "build",
    }
)


def _is_path_allowed(
    resolved: Path,
    workspace_root: Optional[Path],
    extra_readonly_roots: tuple[Path, ...] = (),
) -> bool:
    if workspace_root is None:
        return True
    if resolved.is_relative_to(workspace_root):
        return True
    return any(resolved.is_relative_to(r) for r in extra_readonly_roots)


def _resolve_search_root(
    target_path: Optional[str],
    workspace_root: Optional[Path],
    extra_readonly_roots: tuple[Path, ...] = (),
) -> tuple[Optional[Path], Optional[str]]:
    """解析搜索根目录/文件，并在配置了 workspace_root 时阻止路径穿越（允许只读白名单目录）。"""
    base = workspace_root if workspace_root is not None else Path.cwd().resolve()
    if not target_path or not target_path.strip():
        resolved = base
    else:
        raw = Path(target_path.strip())
        resolved = (base / raw).resolve() if not raw.is_absolute() else raw.resolve()

    if not _is_path_allowed(resolved, workspace_root, extra_readonly_roots):
        return None, (
            f"访问被拒绝：路径 '{target_path}' 超出工作区沙箱范围 ({workspace_root})"
        )
    if not resolved.exists():
        return None, f"错误：路径不存在 — {target_path or str(resolved)}"
    return resolved, None


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """将 POSIX 路径 glob 精准编译为锚定正则（支持 .env、src/*.py、src/**/*.py、**/*.py）。"""
    i, n = 0, len(pattern)
    parts: list[str] = ["^"]
    while i < n:
        c = pattern[i]
        if c == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                if i + 2 < n and pattern[i + 2] == "/":
                    parts.append("(?:.+/)?")
                    i += 3
                else:
                    parts.append(".*")
                    i += 2
            else:
                parts.append("[^/]*")
                i += 1
        elif c == "?":
            parts.append("[^/]")
            i += 1
        elif c == "[":
            j = i + 1
            if j < n and pattern[j] in ("!", "^"):
                j += 1
            if j < n and pattern[j] == "]":
                j += 1
            while j < n and pattern[j] != "]":
                j += 1
            if j >= n:
                parts.append(r"\[")
                i += 1
            else:
                cls = pattern[i + 1 : j].replace("\\", "\\\\")
                if cls.startswith("!"):
                    cls = "^" + cls[1:]
                parts.append(f"[{cls}]")
                i = j + 1
        else:
            parts.append(re.escape(c))
            i += 1
    parts.append("$")
    return re.compile("".join(parts))


def _match_glob(rel_posix: str, pattern: str) -> bool:
    """兼容 Python 3.9 的精确 glob 匹配（正确支持点文件如 '.env'、'.github/**' 及 'src/**/*.py'）。"""
    pat = pattern.strip()
    while pat.startswith("./"):
        pat = pat[2:]
    if not pat:
        return False
    p = PurePosixPath(rel_posix)
    if "/" not in pat:
        return fnmatch.fnmatchcase(p.name, pat)
    return _glob_to_regex(pat).match(rel_posix) is not None


def _is_probably_binary(path: Path) -> bool:
    try:
        with open(path, "rb") as fh:
            sample = fh.read(4096)
        return b"\x00" in sample
    except OSError:
        return True


class GlobFilesParams(BaseModel):
    """按通配符检索工作区文件路径的参数"""

    pattern: str = Field(
        ...,
        min_length=1,
        description="文件通配符模式，例如 '*.py'、'**/*.md'、'src/**/*.py'",
    )
    path: Optional[str] = Field(
        default=None,
        description="可选搜索起始目录（默认当前工作区根目录）",
    )
    max_results: int = Field(
        default=100,
        ge=1,
        le=500,
        description="最大返回文件数量（默认 100，上限 500）",
    )


class GlobFiles(Tool):
    """纯 Python 只读文件通配符查找工具（零 Shell 注入面，受工作区沙箱约束）。"""

    name = "glob_files"
    description = (
        "按通配符模式在工作区内快速查找匹配的文件路径（自动忽略 .git/__pycache__/node_modules 等目录）。\n"
        "优先使用此工具代替 bash find 查找文件，更安全且支持并发只读调度。"
    )
    params_model = GlobFilesParams
    risk_level = ToolRiskLevel.READ_ONLY
    concurrent_safe = True

    def __init__(
        self,
        workspace_root: Optional[Union[str, Path]] = None,
        ignored_dirs: Optional[Iterable[str]] = None,
    ) -> None:
        self.workspace_root: Optional[Path] = (
            Path(workspace_root).resolve() if workspace_root is not None else None
        )
        self.ignored_dirs: frozenset[str] = (
            frozenset(ignored_dirs) if ignored_dirs is not None else DEFAULT_IGNORED_DIRS
        )

    def execute_result(
        self,
        pattern: str,
        path: Optional[str] = None,
        max_results: int = 100,
    ) -> ToolResult:
        pat = pattern.strip()
        if not pat:
            return ToolResult(ok=False, output="错误：pattern 不能为空。", error_code="invalid_args")

        root, err = _resolve_search_root(path, self.workspace_root)
        if err is not None or root is None:
            return ToolResult(ok=False, output=err or "错误：无效路径", error_code="invalid_path")
        if not root.is_dir():
            return ToolResult(
                ok=False,
                output=f"错误：glob_files 目标必须是目录而非文件 — {root}",
                error_code="not_directory",
            )

        matches: list[str] = []
        truncated = False
        for dirpath, dirnames, filenames in os.walk(root):
            # 原地剪枝忽略目录，并按名称排序保证输出确定性
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in self.ignored_dirs
                and not (self.workspace_root is not None and not (Path(dirpath) / d).resolve().is_relative_to(self.workspace_root))
            )
            base_dir = Path(dirpath)
            for fname in sorted(filenames):
                full = base_dir / fname
                if self.workspace_root is not None:
                    try:
                        if not full.resolve().is_relative_to(self.workspace_root):
                            continue
                    except OSError:
                        continue
                rel_posix = full.relative_to(root).as_posix()
                if _match_glob(rel_posix, pat):
                    matches.append(rel_posix)
                    if len(matches) >= max_results:
                        truncated = True
                        break
            if truncated:
                break

        if not matches:
            return ToolResult(
                ok=True,
                output=f"在 {root} 下未找到匹配 '{pat}' 的文件。",
            )

        header = f"[glob_files: 目录={root} | 模式={pat} | 命中 {len(matches)} 个文件]"
        body = "\n".join(matches)
        if truncated:
            body += f"\n... [结果已截断，仅展示前 {max_results} 个文件，请缩小 pattern 或指定子目录 path]"
        return ToolResult(ok=True, output=f"{header}\n{body}")

    def execute(
        self,
        pattern: str,
        path: Optional[str] = None,
        max_results: int = 100,
    ) -> str:
        return self.execute_result(pattern=pattern, path=path, max_results=max_results).output


class GrepSearchParams(BaseModel):
    """按文本或正则检索文件行内容的参数"""

    pattern: str = Field(
        ...,
        min_length=1,
        description="要搜索的文本关键词或正则表达式（regex=True 时按正则解析）",
    )
    path: Optional[str] = Field(
        default=None,
        description="可选搜索目录或单个文件路径（默认当前工作区根目录；支持直接检索落盘日志文件）",
    )
    file_glob: Optional[str] = Field(
        default=None,
        description="可选文件名过滤通配符，例如 '*.py' 或 '*.log'",
    )
    regex: bool = Field(
        default=False,
        description="是否将 pattern 作为正则表达式（默认 False 按字面量搜索）",
    )
    case_sensitive: bool = Field(
        default=True,
        description="是否区分大小写（默认 True）",
    )
    max_results: int = Field(
        default=50,
        ge=1,
        le=200,
        description="最大返回匹配行数（默认 50，上限 200）",
    )


class GrepSearch(Tool):
    """纯 Python 只读文本/正则内容检索工具（返回精确文件路径与行号，零 Shell 注入面）。"""

    name = "grep_search"
    description = (
        "在工作区目录或单个文本文件（含落盘大日志）中检索匹配关键词或正则的行，返回 `路径:行号: 内容`。\n"
        "优先使用此工具代替 bash grep/rg，定位行号后可再调用 read_file(start_line, end_line) 查看上下文。"
    )
    params_model = GrepSearchParams
    risk_level = ToolRiskLevel.READ_ONLY
    concurrent_safe = True

    def __init__(
        self,
        workspace_root: Optional[Union[str, Path]] = None,
        ignored_dirs: Optional[Iterable[str]] = None,
        extra_readonly_roots: Optional[Sequence[Union[str, Path]]] = None,
        max_dir_file_bytes: int = 2 * 1024 * 1024,
        max_single_file_bytes: int = 20 * 1024 * 1024,
        max_line_chars: int = 300,
        block_sensitive_files: bool = True,
    ) -> None:
        self.workspace_root: Optional[Path] = (
            Path(workspace_root).resolve() if workspace_root is not None else None
        )
        self.extra_readonly_roots: tuple[Path, ...] = tuple(
            Path(p).resolve() for p in (extra_readonly_roots or ())
        )
        self.ignored_dirs: frozenset[str] = (
            frozenset(ignored_dirs) if ignored_dirs is not None else DEFAULT_IGNORED_DIRS
        )
        self.max_dir_file_bytes = max(1024, max_dir_file_bytes)
        self.max_single_file_bytes = max(1024, max_single_file_bytes)
        self.max_line_chars = max(80, max_line_chars)
        self.block_sensitive_files = block_sensitive_files

    def _compile_matcher(
        self, pattern: str, *, regex: bool, case_sensitive: bool
    ) -> tuple[Optional[re.Pattern[str]], Optional[str]]:
        flags = 0 if case_sensitive else re.IGNORECASE
        expr = pattern if regex else re.escape(pattern)
        try:
            return re.compile(expr, flags), None
        except re.error as exc:
            return None, f"错误：正则表达式无效（{exc}）。"

    def _search_file(
        self,
        file_path: Path,
        display_name: str,
        compiled: re.Pattern[str],
        size_limit: int,
        remaining: int,
    ) -> tuple[list[str], bool]:
        try:
            if file_path.stat().st_size > size_limit:
                return [], False
        except OSError:
            return [], False
        if _is_probably_binary(file_path):
            return [], False

        hits: list[str] = []
        hit_limit = False
        try:
            with open(file_path, "r", encoding="utf-8") as fh:
                for lineno, line in enumerate(fh, start=1):
                    if compiled.search(line):
                        clean = line.rstrip("\r\n")
                        if len(clean) > self.max_line_chars:
                            clean = clean[: self.max_line_chars] + "..."
                        hits.append(f"{display_name}:{lineno}: {clean}")
                        if len(hits) >= remaining:
                            hit_limit = True
                            break
        except (OSError, UnicodeDecodeError):
            return [], False
        return hits, hit_limit

    def execute_result(
        self,
        pattern: str,
        path: Optional[str] = None,
        file_glob: Optional[str] = None,
        regex: bool = False,
        case_sensitive: bool = True,
        max_results: int = 50,
    ) -> ToolResult:
        if not pattern:
            return ToolResult(ok=False, output="错误：pattern 不能为空。", error_code="invalid_args")

        compiled, err_re = self._compile_matcher(
            pattern, regex=regex, case_sensitive=case_sensitive
        )
        if err_re is not None or compiled is None:
            return ToolResult(ok=False, output=err_re or "正则无效", error_code="invalid_regex")

        target, err_path = _resolve_search_root(
            path, self.workspace_root, self.extra_readonly_roots
        )
        if err_path is not None or target is None:
            return ToolResult(ok=False, output=err_path or "错误：无效路径", error_code="invalid_path")

        results: list[str] = []
        truncated = False

        if target.is_file():
            if self.block_sensitive_files and is_sensitive_secret_file(target):
                return ToolResult(
                    ok=False,
                    output=f"访问被拒绝：禁止检索敏感凭证或私钥文件 '{path}'。",
                    error_code="sensitive_file",
                )
            hits, truncated = self._search_file(
                target,
                target.name,
                compiled,
                self.max_single_file_bytes,
                max_results,
            )
            results.extend(hits)
        else:
            for dirpath, dirnames, filenames in os.walk(target):
                dirnames[:] = sorted(
                    d for d in dirnames
                    if d not in self.ignored_dirs
                    and _is_path_allowed(
                        (Path(dirpath) / d).resolve(),
                        self.workspace_root,
                        self.extra_readonly_roots,
                    )
                )
                base_dir = Path(dirpath)
                for fname in sorted(filenames):
                    full = base_dir / fname
                    if self.block_sensitive_files and is_sensitive_secret_file(full):
                        continue
                    if self.workspace_root is not None:
                        try:
                            if not _is_path_allowed(
                                full.resolve(),
                                self.workspace_root,
                                self.extra_readonly_roots,
                            ):
                                continue
                        except OSError:
                            continue
                    rel_posix = full.relative_to(target).as_posix()
                    if file_glob and not _match_glob(rel_posix, file_glob):
                        continue
                    hits, hit_limit = self._search_file(
                        full,
                        rel_posix,
                        compiled,
                        self.max_dir_file_bytes,
                        max_results - len(results),
                    )
                    results.extend(hits)
                    if hit_limit or len(results) >= max_results:
                        truncated = True
                        break
                if truncated:
                    break

        if not results:
            return ToolResult(
                ok=True,
                output=f"在 {target} 中未找到匹配 '{pattern}' 的内容。",
            )

        header = f"[grep_search: 目标={target} | 命中 {len(results)} 行]"
        body = "\n".join(results)
        if truncated:
            body += f"\n... [结果已截断，仅展示前 {max_results} 行，请缩小 pattern / file_glob 或指定子路径]"
        return ToolResult(ok=True, output=f"{header}\n{body}")

    def execute(
        self,
        pattern: str,
        path: Optional[str] = None,
        file_glob: Optional[str] = None,
        regex: bool = False,
        case_sensitive: bool = True,
        max_results: int = 50,
    ) -> str:
        return self.execute_result(
            pattern=pattern,
            path=path,
            file_glob=file_glob,
            regex=regex,
            case_sensitive=case_sensitive,
            max_results=max_results,
        ).output
