"""
22. 括号生成
中等
数字 n 代表生成括号的对数，请你设计一个函数，用于能够生成所有可能的并且 有效的 括号组合。

示例 1：
输入：n = 3
输出：["((()))","(()())","(())()","()(())","()()()"]

示例 2：
输入：n = 1
输出：["()"]

提示：
1 <= n <= 8
"""

from typing import List


# 解法一：合法性剪枝回溯（open < n 可放左括号，close < open 可放右括号，严格仅生成合法串）
class Solution:
    def generateParenthesis(self, n: int) -> List[str]:
        ans = []
        path = []

        def dfs(left: int, right: int) -> None:
            if len(path) == 2 * n:
                ans.append("".join(path))
                return
            if left < n:
                path.append("(")
                dfs(left + 1, right)
                path.pop()
            if right < left:
                path.append(")")
                dfs(left, right + 1)
                path.pop()

        dfs(0, 0)
        return ans


# 解法二：卡特兰数结构递推（DP：每个合法串唯一拆分为 "(" + a + ")" + b）
class SolutionDP:
    def generateParenthesis(self, n: int) -> List[str]:
        dp = [[] for _ in range(n + 1)]
        dp[0] = [""]
        for i in range(1, n + 1):
            cur = []
            for p in range(i):
                for a in dp[p]:
                    for b in dp[i - 1 - p]:
                        cur.append(f"({a}){b}")
            dp[i] = cur
        return dp[n]


# 解法三：迭代栈/DFS（无递归开销，状态为 (当前串, 已用左括号数, 已用右括号数)）
class SolutionIterative:
    def generateParenthesis(self, n: int) -> List[str]:
        ans = []
        stack = [("", 0, 0)]
        while stack:
            s, left, right = stack.pop()
            if len(s) == 2 * n:
                ans.append(s)
                continue
            if left < n:
                stack.append((s + "(", left + 1, right))
            if right < left:
                stack.append((s + ")", left, right + 1))
        return ans
