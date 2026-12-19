"""
856. 括号的分数
中等
给定一个平衡括号字符串 S，按下述规则计算该字符串的分数：

() 得 1 分。
AB 得 A + B 分，其中 A 和 B 是平衡括号字符串。
(A) 得 2 * A 分，其中 A 是平衡括号字符串。

提示：
S 是平衡括号字符串，且只含有 ( 和 ) 。
2 <= S.length <= 50
"""


# 解法一：栈维护各层累计分数（最推荐，时间 O(n)，空间 O(n)）
# 栈底放 0 表示最外层当前得分。
# - 遇到 '('：开启新的一层，压入 0。
# - 遇到 ')'：弹出当前层得分 inner；
#   若 inner == 0 说明是紧邻的 "()"，贡献为 1；否则为 2 * inner。
#   将其累加到外层栈顶 st[-1]。
class Solution:
    def scoreOfParentheses(self, s: str) -> int:
        st = [0]
        for ch in s:
            if ch == '(':
                st.append(0)
            else:
                inner = st.pop()
                st[-1] += max(2 * inner, 1)
        return st[0]


# 解法二：深度贡献法（最优解，时间 O(n)，空间 O(1)）
# 只有最内层的 "()" 会真正产生原始分值 1；它外面包裹了 depth 层括号，
# 就被乘以了 2^depth。所以把所有 "()" 的贡献 1 << depth 相加即可。
class SolutionDepth:
    def scoreOfParentheses(self, s: str) -> int:
        ans = 0
        depth = 0
        for i, ch in enumerate(s):
            if ch == '(':
                depth += 1
            else:
                depth -= 1
                if s[i - 1] == '(':
                    ans += 1 << depth
        return ans


# 解法三：分治递归（便于理解定义，最坏时间 O(n^2)，空间 O(n)）
# 根据 balance 归零位置把字符串拆成 AB 或 (A)。
class SolutionDivideConquer:
    def scoreOfParentheses(self, s: str) -> int:
        def dfs(l: int, r: int) -> int:
            if r - l == 2:
                return 1
            balance = 0
            for i in range(l, r):
                balance += 1 if s[i] == '(' else -1
                if balance == 0:
                    # 情况一：整个区间是一个完整的外壳 (A)
                    if i == r - 1:
                        return 2 * dfs(l + 1, r - 1)
                    # 情况二：拆分成 A + B
                    return dfs(l, i + 1) + dfs(i + 1, r)
            return 0

        return dfs(0, len(s))
