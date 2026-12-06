import fcntl
import hashlib
import tempfile
from pathlib import Path


class FileGuard:
    """
        Read-before-Write + SHA-256 校验 防止write工具覆写
    """
    
    def __init__(self) -> None:
        # seen_hashes 存储已读文件的哈希表，每次读/写文件时维护，写文件前进行哈希检验
        self.seen_hashes: dict[Path, str] = {}
        # 锁文件目录
        self._lock_dir = Path(tempfile.gettempdir()) / "agent_locks"
        self._lock_dir.mkdir(parents=True, exist_ok=True)
    
    @staticmethod    
    def _sha256(data):
        return hashlib.sha256(data).hexdigest()
    
    def _lock_path(self, target: Path):
        
        key = self._sha256(str(target).encode("utf-8"))[:16]
        return self._lock_dir / f"{key}.lock"
    
    def read(self, file_path: str) -> str:
        path = Path(file_path).resolve()  # 统一成规范绝对路径，防 "./a.txt" 与 "a.txt" 错位
        try:  # 为了算哈希值需要 raw byte 所以直接读这个，后续再转回 utf-8
            raw = path.read_bytes()
        except FileNotFoundError:
            return f"错误：文件不存在 — {file_path}"
        except PermissionError:
            return f"错误：没有权限读取 — {file_path}"
        except IsADirectoryError:
            return f"错误：目标是目录而非文件 — {file_path}"

        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return f"错误：文件不是 UTF-8 文本，无法直接读取 — {file_path}"

        # 存一份读文件时候的哈希值
        self.seen_hashes[path] = self._sha256(raw)
        return text if text else "(文件为空)"

    def write(self, file_path: str, content: str) -> str:
        path = Path(file_path).resolve()
        # 得到锁文件的路径
        lock_path = self._lock_path(path)

        try:
            with open(lock_path, "a") as lock_file:
                fcntl.flock(lock_file, fcntl.LOCK_EX)
                try:
                    if path.exists():
                        expected = self.seen_hashes.get(path)
                        if expected is None:
                            return (
                                f"写入被拒绝：{file_path} 已存在，但当前会话尚未读取。"
                                "请先调用 read_file 查看最新内容后再修改。"
                            )

                        current = self._sha256(path.read_bytes())
                        if current != expected:
                            # 注意：冲突时先重新 read_file！
                            return (
                                f"写入冲突：{file_path} 在你上次读取后已被其他会话或外部修改 "
                                f"(expected={expected[:10]}, current={current[:10]})。"
                                "请先重新调用 read_file 获取最新版本并合并改动后再写入。"
                            )

                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(content, encoding="utf-8")
                    new_sha = self._sha256(path.read_bytes())
                    self.seen_hashes[path] = new_sha
                    return f"写入文件完成：{file_path} (sha={new_sha[:10]})"
                finally:
                    fcntl.flock(lock_file, fcntl.LOCK_UN)
        except PermissionError:
            return f"错误：没有权限写入 — {file_path}"
        except OSError as e:
            return f"错误：写入文件失败 — {e}"        