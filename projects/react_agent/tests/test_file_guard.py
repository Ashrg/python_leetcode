import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from react_agent.tools.file_guard import FileGuard
from react_agent.tools.tools import ReadFile, WriteFile


def test_file_guard() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target = str(Path(tmp) / "nested" / "doc.md")
        missing = str(Path(tmp) / "missing.txt")
        binary_file = Path(tmp) / "img.bin"
        binary_file.write_bytes(b"\xff\xfe\x00\x80")

        guard_a, guard_b = FileGuard(), FileGuard()
        read_a, write_a = ReadFile(guard_a), WriteFile(guard_a)
        read_b, write_b = ReadFile(guard_b), WriteFile(guard_b)

        # 1. 新建文件无需先读，自动建父目录并成功写入
        res1 = write_a.execute(file_path=target, content="v1: 初始内容\n")
        assert "写入文件完成" in res1, res1

        # 2. 已有文件未读先写 -> 触发 Read-before-Write 拦截
        res2 = write_b.execute(file_path=target, content="盲覆盖")
        assert "写入被拒绝" in res2, res2

        # 3. 双会话并发读 v1 -> A 先写 v2 -> B 拿旧认知写被拦截 -> B 重读合并写 v3
        assert "v1: 初始内容" in read_a.execute(file_path=target)
        assert "v1: 初始内容" in read_b.execute(file_path=target)

        res3 = write_a.execute(file_path=target, content="v1: 初始内容\nA加的居中图注\n")
        assert "写入文件完成" in res3, res3

        res4 = write_b.execute(file_path=target, content="v1: 初始内容\nB改的图表\n")
        assert "写入冲突" in res4, res4
        assert "A加的居中图注" in Path(target).read_text(encoding="utf-8")

        latest = read_b.execute(file_path=target)
        assert "A加的居中图注" in latest, latest
        res5 = write_b.execute(file_path=target, content=latest + "B改的图表\n")
        assert "写入文件完成" in res5, res5
        final_text = Path(target).read_text(encoding="utf-8")
        assert "A加的居中图注" in final_text and "B改的图表" in final_text

        # 4. 读取不存在文件与非 UTF-8 二进制文件 -> 返回友好提示不崩溃
        res_missing = read_a.execute(file_path=missing)
        assert "错误：文件不存在" in res_missing, res_missing

        res_bin = read_a.execute(file_path=str(binary_file))
        assert "错误：文件不是 UTF-8 文本" in res_bin, res_bin

        print("ALL 4 SCENARIOS PASSED!")
        print("--- final doc.md ---")
        print(final_text.strip())


if __name__ == "__main__":
    test_file_guard()
