"""
71. 简化路径
中等
给你一个字符串 path ，表示指向某一文件或目录的 Unix 风格 绝对路径 （以 '/' 开头），请你将其转化为更加简洁的 规范路径。

在 Unix 风格的文件系统中规则如下：
- 一个点 '.' 表示当前目录本身。
- 此外，两个点 '..' 表示将目录切换到上一级（指向父目录）。
- 任意多个连续的斜杠（即，'//' 或 '///'）都被视为单个斜杠 '/'。
- 任何其他格式的点（例如，'...' 或 '....'）均被视为有效的文件/目录名称。

返回的 规范路径 必须遵循下述格式：
- 始终以斜杠 '/' 开头。
- 两个目录名之间必须只有一个斜杠 '/' 。
- 最后一个目录名（如果存在）不能 以 '/' 结尾。
- 此外，路径仅包含从根目录到目标文件或目录的路径上的目录（即，不含 '.' 或 '..'）。

返回简化后得到的 规范路径 。

示例 1：
输入：path = "/home/"
输出："/home"

示例 2：
输入：path = "/home//foo/"
输出："/home/foo"

示例 3：
输入：path = "/home/user/Documents/../Pictures"
输出："/home/user/Pictures"

示例 4：
输入：path = "/../"
输出："/"

示例 5：
输入：path = "/.../a/../b/c/../d/./"
输出："/.../b/d"

提示：
1 <= path.length <= 3000
path 由英文字母，数字，'.'，'/' 或 '_' 组成。
path 是一个有效的 Unix 风格绝对路径。
"""


# 解法一：split + 栈（忽略空串和 '.'，遇 '..' 弹栈，其余入栈）
class Solution:
    def simplifyPath(self, path: str) -> str:
        st = []
        for part in path.split('/'):
            if part == '' or part == '.':
                continue
            if part == '..':
                if st:
                    st.pop()
            else:
                st.append(part)
        return '/' + '/'.join(st)


# 解法二：倒序遍历计数（不用栈，用 skip 记录待跳过的目录层数）
class SolutionReverse:
    def simplifyPath(self, path: str) -> str:
        parts = path.split('/')
        res = []
        skip = 0
        for part in reversed(parts):
            if part == '' or part == '.':
                continue
            if part == '..':
                skip += 1
            elif skip > 0:
                skip -= 1
            else:
                res.append(part)
        res.reverse()
        return '/' + '/'.join(res)
