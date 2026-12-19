"""
921. 使括号有效的最少添加
中等
只有满足下面几点之一，括号字符串才是有效的：

它是一个空字符串，或者
它可以被写成 AB （A 与 B 连接）, 其中 A 和 B 都是有效字符串，或者
它可以被写成 (A)，其中 A 是一个有效字符串。
给定一个括号字符串 s 。在每一次操作中，你都可以插入一个括号到字符串的任何位置。
返回使结果字符串 s 有效而必须添加的最少括号数。

提示：
1 <= s.length <= 1000
s 只包含 '(' 和 ')' 字符。
"""


# 解法一：栈模拟（直观通法，时间 O(n)，空间 O(n)）
class SolutionStack:
    def minAddToMakeValid(self, s: str) -> int:
        st = []
        for ch in s:
            if ch == ')' and st and st[-1] == '(':
                st.pop()
            else:
                st.append(ch)
        return len(st)


# 解法二：贪心计数（空间最优，时间 O(n)，空间 O(1)）
# 只有一个括号类型时，栈里只剩未匹配的 ')' 和 '('，可直接用计数器替代：
# - need_left：前面遇到无法匹配的 ')'，必须在左侧补 '('
# - open_cnt：当前尚未被匹配的 '(' 数量，遍历结束时每个都要在右侧补 ')'
class Solution:
    def minAddToMakeValid(self, s: str) -> int:
        open_cnt = 0
        need_left = 0
        for ch in s:
            if ch == '(':
                open_cnt += 1
            elif open_cnt > 0:
                open_cnt -= 1
            else:
                need_left += 1
        return need_left + open_cnt


# 解法三：迭代消除 "()"（思路极简，最坏时间 O(n^2)，空间 O(n)，仅作对比）
class SolutionReplace:
    def minAddToMakeValid(self, s: str) -> int:
        while "()" in s:
            s = s.replace("()", "")
        return len(s)
