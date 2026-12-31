from __future__ import annotations

import fcntl
import hashlib
import os
import stat
import tempfile
import threading
from pathlib import Path
from typing import Optional, Sequence, Union


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    """将文本内容原子写入目标路径。

    在同目录创建临时文件并写入，通过 os.replace 原子替换目标文件，
    避免进程异常中断时留下半截或损坏文件；若目标文件已存在则保留其原有权限位。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    existing_mode: int | None = None
    if path.exists():
        existing_mode = stat.S_IMODE(path.stat().st_mode)

    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding=encoding) as tmp_file:
            tmp_file.write(content)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        if existing_mode is not None:
            os.chmod(tmp_path, existing_mode)
        os.replace(str(tmp_path), str(path))
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


_SAFE_ENV_TEMPLATE_SUFFIXES: tuple[str, ...] = (
    ".example",
    ".sample",
    ".template",
    ".dist",
    ".schema",
)
_SENSITIVE_KEY_SUFFIXES: tuple[str, ...] = (
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".kdbx",
)
_SENSITIVE_EXACT_FILENAMES: frozenset[str] = frozenset(
    {
        "id_rsa",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        ".netrc",
        ".npmrc",
        ".pypirc",
    }
)


def is_sensitive_secret_file(path: Union[str, Path]) -> bool:
    """判断路径是否为包含明文凭证或私钥的敏感文件（放行 .env.example 等模板）。"""
    name = Path(path).name.lower()
    if not name:
        return False
    if name == ".env" or name.startswith(".env."):
        if name.endswith(_SAFE_ENV_TEMPLATE_SUFFIXES):
            return False
        return True
    if name in _SENSITIVE_EXACT_FILENAMES:
        return True
    if name.endswith(_SENSITIVE_KEY_SUFFIXES):
        return True
    return False


class FileGuard:
    """
        Read-before-Write + SHA-256 校验 防止write工具覆写
    """
    
    def __init__(
        self,
        workspace_root: Optional[Union[str, Path]] = None,
        extra_readonly_roots: Optional[Sequence[Union[str, Path]]] = None,
        *,
        block_sensitive_files: bool = True,
    ) -> None:
        # 可选工作区沙箱根目录；设置后拦截一切越界写，读操作额外放行 extra_readonly_roots（如 spillover 目录）
        self.workspace_root: Optional[Path] = (
            Path(workspace_root).resolve() if workspace_root is not None else None
        )
        self.extra_readonly_roots: tuple[Path, ...] = tuple(
            Path(p).resolve() for p in (extra_readonly_roots or ())
        )
        self.block_sensitive_files: bool = block_sensitive_files
        # seen_hashes 存储已读文件的哈希表，每次读/写文件时维护，写文件前进行哈希检验
        self.seen_hashes: dict[Path, str] = {}
        self._hashes_lock = threading.Lock()
        # 锁文件目录
        self._lock_dir = Path(tempfile.gettempdir()) / "agent_locks"
        self._lock_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(
        self,
        file_path: str,
        *,
        allow_extra_readonly: bool = False,
    ) -> tuple[Optional[Path], Optional[str]]:
        """解析规范路径，并在启用 workspace_root 时拦截路径穿越（读操作可额外放行只读白名单目录）。"""
        if not file_path or not file_path.strip():
            return None, "错误：文件路径不能为空"
        raw = Path(file_path)
        if self.workspace_root is not None and not raw.is_absolute():
            path = (self.workspace_root / raw).resolve()
        else:
            path = raw.resolve()

        if self.workspace_root is not None and not path.is_relative_to(
            self.workspace_root
        ):
            if allow_extra_readonly and any(
                path.is_relative_to(extra_root)
                for extra_root in self.extra_readonly_roots
            ):
                return path, None
            return None, (
                f"访问被拒绝：路径 '{file_path}' 超出工作区沙箱范围 "
                f"({self.workspace_root})"
            )
        return path, None
    
    @staticmethod    
    def _sha256(data):
        return hashlib.sha256(data).hexdigest()
    
    def _lock_path(self, target: Path):
        
        key = self._sha256(str(target).encode("utf-8"))[:16]
        return self._lock_dir / f"{key}.lock"
    
    def read_result(
        self,
        file_path: str,
        *,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
    ) -> tuple[bool, str, Optional[str]]:
        """读取文件并返回 (ok, output, error_code)，支持可选 1-based 行号区间分页。"""
        path, err = self._resolve_safe_path(file_path, allow_extra_readonly=True)
        if err is not None or path is None:
            return False, err or "错误：无效文件路径", "invalid_path"
        if self.block_sensitive_files and is_sensitive_secret_file(path):
            return (
                False,
                f"访问被拒绝：禁止直接读取敏感凭证或私钥文件 '{file_path}'（防止密钥明文进入上下文与历史库）。",
                "sensitive_file",
            )

        if start_line is not None and start_line < 1:
            return False, "错误：start_line 必须 >= 1。", "invalid_args"
        if end_line is not None and end_line < 1:
            return False, "错误：end_line 必须 >= 1。", "invalid_args"
        if start_line is not None and end_line is not None and end_line < start_line:
            return (
                False,
                f"错误：end_line ({end_line}) 不能小于 start_line ({start_line})。",
                "invalid_args",
            )

        try:  # 为了算哈希值需要 raw byte 所以直接读这个，后续再转回 utf-8
            raw = path.read_bytes()
        except FileNotFoundError:
            return False, f"错误：文件不存在 — {file_path}", "not_found"
        except PermissionError:
            return False, f"错误：没有权限读取 — {file_path}", "os_permission_denied"
        except IsADirectoryError:
            return False, f"错误：目标是目录而非文件 — {file_path}", "is_directory"

        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return False, f"错误：文件不是 UTF-8 文本，无法直接读取 — {file_path}", "decode_error"

        file_sha = self._sha256(raw)

        if not text:
            with self._hashes_lock:
                self.seen_hashes[path] = file_sha
            return True, "(文件为空)", None

        # 未指定行区间时保持原文返回，确保向后兼容整文件读后写场景
        if start_line is None and end_line is None:
            with self._hashes_lock:
                self.seen_hashes[path] = file_sha
            return True, text, None

        lines = text.splitlines()
        total_lines = len(lines)
        s = start_line if start_line is not None else 1
        e = min(end_line if end_line is not None else total_lines, total_lines)
        if s > total_lines:
            # 越界失败读取不得标记为已读，防止绕过 Read-before-Write
            return (
                False,
                f"错误：start_line ({s}) 超出文件总行数 ({total_lines}) — {file_path}",
                "invalid_range",
            )

        with self._hashes_lock:
            self.seen_hashes[path] = file_sha

        width = len(str(e))
        numbered = [
            f"{idx:>{width}d} | {lines[idx - 1]}"
            for idx in range(s, e + 1)
        ]
        header = f"[文件: {file_path} | 显示第 {s}-{e} 行 / 共 {total_lines} 行]"
        return True, header + "\n" + "\n".join(numbered), None

    def read(
        self,
        file_path: str,
        *,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
    ) -> str:
        return self.read_result(
            file_path, start_line=start_line, end_line=end_line
        )[1]

    def write_result(self, file_path: str, content: str) -> tuple[bool, str, Optional[str]]:
        """写入文件并返回 (ok, output, error_code)，供结构化 ToolResult 使用。"""
        path, err = self._resolve_safe_path(file_path)
        if err is not None or path is None:
            return False, err or "错误：无效文件路径", "invalid_path"
        if self.block_sensitive_files and is_sensitive_secret_file(path):
            return (
                False,
                f"访问被拒绝：禁止写入或覆盖敏感凭证/私钥文件 '{file_path}'。",
                "sensitive_file",
            )
        # 得到锁文件的路径
        lock_path = self._lock_path(path)

        try:
            with open(lock_path, "a") as lock_file:
                fcntl.flock(lock_file, fcntl.LOCK_EX)
                try:
                    if path.exists():
                        with self._hashes_lock:
                            expected = self.seen_hashes.get(path)
                        if expected is None:
                            return (
                                False,
                                (
                                    f"写入被拒绝：{file_path} 已存在，但当前会话尚未读取。"
                                    "请先调用 read_file 查看最新内容后再修改。"
                                ),
                                "read_before_write",
                            )

                        current = self._sha256(path.read_bytes())
                        if current != expected:
                            # 注意：冲突时先重新 read_file！
                            return (
                                False,
                                (
                                    f"写入冲突：{file_path} 在你上次读取后已被其他会话或外部修改 "
                                    f"(expected={expected[:10]}, current={current[:10]})。"
                                    "请先重新调用 read_file 获取最新版本并合并改动后再写入。"
                                ),
                                "write_conflict",
                            )

                    atomic_write_text(path, content, encoding="utf-8")
                    new_sha = self._sha256(path.read_bytes())
                    with self._hashes_lock:
                        self.seen_hashes[path] = new_sha
                    return True, f"写入文件完成：{file_path} (sha={new_sha[:10]})", None
                finally:
                    fcntl.flock(lock_file, fcntl.LOCK_UN)
        except PermissionError:
            return False, f"错误：没有权限写入 — {file_path}", "os_permission_denied"
        except OSError as e:
            return False, f"错误：写入文件失败 — {e}", "os_error"

    def write(self, file_path: str, content: str) -> str:
        return self.write_result(file_path, content)[1]

    def edit_result(
        self,
        file_path: str,
        old_str: str,
        new_str: str,
        replace_all: bool = False,
    ) -> tuple[bool, str, Optional[str]]:
        """对已有 UTF-8 文本文件执行带并发锁与版本校验的局部精确替换，返回 (ok, output, error_code)。"""
        path, err = self._resolve_safe_path(file_path)
        #常规检验
        if err is not None or path is None:
            return False, err or "错误：无效文件路径", "invalid_path"
        if self.block_sensitive_files and is_sensitive_secret_file(path):
            return (
                False,
                f"访问被拒绝：禁止编辑敏感凭证/私钥文件 '{file_path}'。",
                "sensitive_file",
            )

        if not old_str:
            return False, "错误：old_str 不能为空，如需新建或重写文件请使用 write_file。", "invalid_args"
        if old_str == new_str:
            return True, "提示：old_str 与 new_str 相同，未对文件做任何修改。", None

        lock_path = self._lock_path(path)
        try:
            with open(lock_path, "a") as lock_file:
                fcntl.flock(lock_file, fcntl.LOCK_EX)
                try:
                    if not path.exists():
                        return False, f"错误：文件不存在 — {file_path}。如需新建文件请使用 write_file。", "not_found"
                    if path.is_dir():
                        return False, f"错误：目标是目录而非文件 — {file_path}", "is_directory"

                    with self._hashes_lock:
                        expected = self.seen_hashes.get(path)
                    if expected is None:
                        return (
                            False,
                            (
                                f"编辑被拒绝：{file_path} 尚未被当前会话读取。"
                                "请先调用 read_file 查看最新内容后再编辑。"
                            ),
                            "read_before_write",
                        )

                    raw = path.read_bytes()
                    try:
                        text = raw.decode("utf-8")
                    except UnicodeDecodeError:
                        return False, f"错误：文件不是 UTF-8 文本，无法编辑 — {file_path}", "decode_error"
                    #与write不同 局部修改在哈希值错误后需进一步检查
                    current = self._sha256(raw)
                    concurrent_changed = current != expected
                    count = text.count(old_str)

                    if count == 0:
                        if concurrent_changed:
                            return (
                                False,
                                (
                                    f"编辑冲突：{file_path} 在你上次读取后已被其他会话或外部修改 "
                                    f"(expected={expected[:10]}, current={current[:10]})，且未找到目标片段 old_str。"
                                    "请先重新调用 read_file 获取最新版本后再编辑。"
                                ),
                                "edit_conflict",
                            )
                        return (
                            False,
                            (
                                f"编辑失败：在 {file_path} 中未找到目标片段 old_str，"
                                "请检查空格、缩进和换行是否与原文完全一致，或重新调用 read_file 确认。"
                            ),
                            "not_found_match",
                        )
                    #考虑到大模型的记忆 上一次edit得到了新的待替换文本也在替换范围内
                    if count > 1 and not replace_all:
                        if concurrent_changed:
                            return (
                                False,
                                (
                                    f"编辑冲突：{file_path} 已被其他会话或外部修改 "
                                    f"(expected={expected[:10]}, current={current[:10]})，且目标片段 old_str 匹配到 {count} 处（不唯一）。"
                                    "请重新调用 read_file 并补充更多上下文后重试。"
                                ),
                                "edit_conflict",
                            )
                        return (
                            False,
                            (
                                f"编辑失败：在 {file_path} 中找到 {count} 处相同的 old_str，无法唯一定位。"
                                "请补充更多前后上下文使其唯一，或设置 replace_all=True 全部替换。"
                            ),
                            "ambiguous_match",
                        )

                    if concurrent_changed and replace_all:
                        return (
                            False,
                            (
                                f"编辑冲突：{file_path} 在你上次读取后已被其他会话或外部修改 "
                                f"(expected={expected[:10]}, current={current[:10]})，为避免 replace_all 误改他人新增内容，"
                                "请先重新调用 read_file 后再编辑。"
                            ),
                            "edit_conflict",
                        )

                    updated = (text.replace(old_str, new_str) if replace_all else text.replace(old_str, new_str, 1))
                    replaced_count = count if replace_all else 1

                    atomic_write_text(path, updated, encoding="utf-8")
                    new_sha = self._sha256(path.read_bytes())
                    with self._hashes_lock:
                        self.seen_hashes[path] = new_sha
                    #替换情况
                    if concurrent_changed:
                        return (
                            True,
                            (
                                f"局部编辑完成（已自动保留文件其他区域的外部更新）：{file_path}，"
                                f"替换 {replaced_count} 处 (sha={new_sha[:10]})"
                            ),
                            None,
                        )
                    #未替换情况
                    return True, f"局部编辑完成：{file_path}，替换 {replaced_count} 处 (sha={new_sha[:10]})", None
                finally:
                    fcntl.flock(lock_file, fcntl.LOCK_UN)
        except PermissionError:
            return False, f"错误：没有权限写入 — {file_path}", "os_permission_denied"
        except IsADirectoryError:
            return False, f"错误：目标是目录而非文件 — {file_path}", "is_directory"
        except OSError as e:
            return False, f"错误：编辑文件失败 — {e}", "os_error"

    def edit(self, file_path: str, old_str: str, new_str: str, replace_all: bool = False) -> str:
        """对已有 UTF-8 文本文件执行带并发锁与版本校验的局部精确替换。"""
        return self.edit_result(file_path, old_str, new_str, replace_all=replace_all)[1]
