import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from react_agent.tools.file_guard import FileGuard
from react_agent.tools.tools import EditFile, ReadFile, WriteFile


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


def test_edit_file_guard() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target_path = Path(tmp) / "app.py"
        target = str(target_path)
        missing = str(Path(tmp) / "not_found.py")

        guard_a, guard_b = FileGuard(), FileGuard()
        read_a, write_a, edit_a = ReadFile(guard_a), WriteFile(guard_a), EditFile(guard_a)
        read_b, edit_b = ReadFile(guard_b), EditFile(guard_b)

        # 初始写入（123456 连续编辑用例 + 头尾非重叠结构 + 重复片段）
        init_content = (
            "HEADER = 'v1'\n"
            "SEQ = '123456'\n"
            "dup = 1\n"
            "dup = 1\n"
            "FOOTER = 'end'\n"
        )
        assert "写入文件完成" in write_a.execute(file_path=target, content=init_content)

        # 1. 未读先编辑 -> 触发 Read-before-Write 拦截
        r_unread = edit_b.execute(file_path=target, old_str="HEADER = 'v1'", new_str="HEADER = 'v2'")
        assert "编辑被拒绝" in r_unread, r_unread

        # 2. 正常唯一替换 + 同一 Session 连续两次 edit_file（无需重读，验证 seen_hashes 更新）
        assert "HEADER = 'v1'" in read_a.execute(file_path=target)
        r_e1 = edit_a.execute(file_path=target, old_str="234", new_str="235")
        assert "局部编辑完成" in r_e1, r_e1
        # 第二次直接基于更新后的 '123556' 编辑，不应要求重读
        r_e2 = edit_a.execute(file_path=target, old_str="556", new_str="546")
        assert "局部编辑完成" in r_e2, r_e2
        assert "SEQ = '123546'" in target_path.read_text(encoding="utf-8")

        # 3. 0 匹配 / 多处匹配默认拦截 / replace_all=True 全部替换
        r_miss = edit_a.execute(file_path=target, old_str="NOT_EXISTS", new_str="X")
        assert "编辑失败" in r_miss, r_miss

        r_multi = edit_a.execute(file_path=target, old_str="dup = 1", new_str="dup = 2")
        assert "编辑失败" in r_multi and "2 处" in r_multi, r_multi

        r_all = edit_a.execute(file_path=target, old_str="dup = 1", new_str="dup = 2", replace_all=True)
        assert "替换 2 处" in r_all, r_all
        assert target_path.read_text(encoding="utf-8").count("dup = 2") == 2

        # 4. 双会话非重叠区域并发编辑：A/B 同读后 A 改头部、B 改尾部 -> B 局部放行且双方改动均保留
        assert "HEADER = 'v1'" in read_a.execute(file_path=target)
        assert "HEADER = 'v1'" in read_b.execute(file_path=target)

        assert "局部编辑完成" in edit_a.execute(
            file_path=target, old_str="HEADER = 'v1'", new_str="HEADER = 'v2_by_A'"
        )
        r_non_overlap = edit_b.execute(
            file_path=target, old_str="FOOTER = 'end'", new_str="FOOTER = 'end_by_B'"
        )
        assert "局部编辑完成" in r_non_overlap and "外部更新" in r_non_overlap, r_non_overlap
        content_after = target_path.read_text(encoding="utf-8")
        assert "HEADER = 'v2_by_A'" in content_after and "FOOTER = 'end_by_B'" in content_after

        # 5. 双会话重叠区域并发编辑冲突：A 先改 SEQ，B 用旧片段编辑被拦截，且 seen_hashes 不刷新
        assert "SEQ = '123546'" in read_a.execute(file_path=target)
        assert "SEQ = '123546'" in read_b.execute(file_path=target)
        old_b_sha = guard_b.seen_hashes[target_path.resolve()]

        assert "局部编辑完成" in edit_a.execute(file_path=target, old_str="123546", new_str="999999")
        r_conflict = edit_b.execute(file_path=target, old_str="123546", new_str="000000")
        assert "编辑冲突" in r_conflict, r_conflict
        assert guard_b.seen_hashes[target_path.resolve()] == old_b_sha
        assert "SEQ = '999999'" in target_path.read_text(encoding="utf-8")

        # B 重读后再编辑成功
        assert "SEQ = '999999'" in read_b.execute(file_path=target)
        assert "局部编辑完成" in edit_b.execute(file_path=target, old_str="999999", new_str="888888")
        assert "SEQ = '888888'" in target_path.read_text(encoding="utf-8")

        # 6. 并发改动后 replace_all=True 触发编辑冲突保护
        assert "dup = 2" in read_a.execute(file_path=target)
        assert "dup = 2" in read_b.execute(file_path=target)
        assert "局部编辑完成" in edit_a.execute(
            file_path=target, old_str="HEADER = 'v2_by_A'", new_str="HEADER = 'v3_by_A'"
        )
        r_all_conflict = edit_b.execute(
            file_path=target, old_str="dup = 2", new_str="dup = 3", replace_all=True
        )
        assert "编辑冲突" in r_all_conflict, r_all_conflict

        # 7. 边界场景与 OpenAI schema / safe_execute 校验
        assert "old_str 不能为空" in edit_a.execute(file_path=target, old_str="", new_str="x")
        assert "文件不存在" in edit_a.execute(file_path=missing, old_str="a", new_str="b")

        schema = edit_a.get_openai_schema()
        assert schema["function"]["name"] == "edit_file"
        assert "old_str" in schema["function"]["parameters"]["properties"]
        assert "replace_all" in schema["function"]["parameters"]["properties"]

        safe_res = edit_a.safe_execute(
            {
                "file_path": target,
                "old_str": "FOOTER = 'end_by_B'",
                "new_str": "FOOTER = 'end_safe'",
            }
        )
        assert "局部编辑完成" in safe_res, safe_res


if __name__ == "__main__":
    test_file_guard()
    test_edit_file_guard()
