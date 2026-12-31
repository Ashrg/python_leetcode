"""
131. 分割回文串
中等
给你一个字符串 s，请你将 s 分割成一些 子串，使每个子串都是 回文串 。返回 s 所有可能的分割方案。

示例 1：
输入：s = "aab"
输出：[["a","a","b"],["aa","b"]]

示例 2：
输入：s = "a"
输出：[["a"]]

提示：
1 <= s.length <= 16
s 仅由小写英文字母组成
"""

from typing import List


# 解法一：预处理区间回文 DP 表 + 回溯枚举分割点（O(1) 判回文，时间 O(n * 2^n)）
class Solution:
    def partition(self, s: str) -> List[List[str]]:
        n = len(s)
        # is_pal[i][j] 表示 s[i..j] 是否为回文串
        is_pal = [[True] * n for _ in range(n)]
        for i in range(n - 2, -1, -1):
            for j in range(i + 1, n):
                is_pal[i][j] = (s[i] == s[j]) and is_pal[i + 1][j - 1]

        ans = []
        path = []

        def dfs(start: int) -> None:
            if start == n:
                ans.append(path.copy())
                return
            for end in range(start, n):
                if is_pal[start][end]:
                    path.append(s[start : end + 1])
                    dfs(end + 1)
                    path.pop()

        dfs(0)
        return ans


# 解法二：直接双指针判回文 + 回溯（无需额外 O(n^2) 预处理表，适合短串或稀疏命中）
class SolutionTwoPointers:
    def partition(self, s: str) -> List[List[str]]:
        n = len(s)
        ans = []
        path = []

        def is_pal(l: int, r: int) -> bool:
            while l < r:
                if s[l] != s[r]:
                    return False
                l += 1
                r -= 1
            return True

        def dfs(start: int) -> None:
            if start == n:
                ans.append(path.copy())
                return
            for end in range(start, n):
                if is_pal(start, end):
                    path.append(s[start : end + 1])
                    dfs(end + 1)
                    path.pop()

        dfs(0)
        return ans


# 解法三：自底向上 DP 存所有切分方案（dp[i] 为前缀 s[:i] 的全部回文分割）
class SolutionDP:
    def partition(self, s: str) -> List[List[str]]:
        n = len(s)
        is_pal = [[True] * n for _ in range(n)]
        for i in range(n - 2, -1, -1):
            for j in range(i + 1, n):
                is_pal[i][j] = (s[i] == s[j]) and is_pal[i + 1][j - 1]

        dp = [[] for _ in range(n + 1)]
        dp[0] = [[]]
        for r in range(n):
            for l in range(r + 1):
                if is_pal[l][r]:
                    piece = s[l : r + 1]
                    for prefix in dp[l]:
                        dp[r + 1].append(prefix + [piece])
        return dp[n]
