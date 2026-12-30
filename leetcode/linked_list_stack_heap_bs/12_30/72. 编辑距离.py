"""
72. 编辑距离
中等
给你两个单词 word1 和 word2， 请返回将 word1 转换成 word2 所使用的最少操作数  。

你可以对一个单词进行如下三种操作：
- 插入一个字符
- 删除一个字符
- 替换一个字符

示例 1：
输入：word1 = "horse", word2 = "ros"
输出：3
解释：
horse -> rorse (将 'h' 替换为 'r')
rorse -> rose (删除 'r')
rose -> ros (删除 'e')

示例 2：
输入：word1 = "intention", word2 = "execution"
输出：5
解释：
intention -> inention (删除 't')
inention -> enention (将 'i' 替换为 'e')
enention -> exention (将 'n' 替换为 'x')
exention -> exection (将 'n' 替换为 'c')
exection -> execution (插入 'u')

提示：
0 <= word1.length, word2.length <= 500
word1 和 word2 由小写英文字母组成
"""

from functools import lru_cache


# 解法一：双序列 DP 一维空间压缩（时间 O(mn)，空间 O(min(m, n))，面试最优）
class Solution:
    def minDistance(self, word1: str, word2: str) -> int:
        if len(word1) < len(word2):
            word1, word2 = word2, word1
        n = len(word2)
        dp = list(range(n + 1))

        for i, c1 in enumerate(word1, 1):
            prev_diag = dp[0]
            dp[0] = i
            for j, c2 in enumerate(word2, 1):
                tmp = dp[j]
                if c1 == c2:
                    dp[j] = prev_diag
                else:
                    # 分别对应：替换(prev_diag)、删除 c1(dp[j])、插入 c2(dp[j-1])
                    dp[j] = 1 + min(prev_diag, dp[j], dp[j - 1])
                prev_diag = tmp
        return dp[n]


# 解法二：自顶向下记忆化搜索（直观展示三决策状态转移，时间 O(mn)，空间 O(mn)）
class SolutionMemo:
    def minDistance(self, word1: str, word2: str) -> int:
        @lru_cache(maxsize=None)
        def dfs(i: int, j: int) -> int:
            if i == 0:
                return j
            if j == 0:
                return i
            if word1[i - 1] == word2[j - 1]:
                return dfs(i - 1, j - 1)
            return 1 + min(dfs(i - 1, j - 1), dfs(i - 1, j), dfs(i, j - 1))

        return dfs(len(word1), len(word2))
