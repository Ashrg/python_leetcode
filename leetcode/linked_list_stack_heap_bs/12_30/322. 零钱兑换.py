"""
322. 零钱兑换
中等
给你一个整数数组 coins ，表示不同面额的硬币；以及一个整数 amount ，表示总金额。

计算并返回可以凑成总金额所需的 最少的硬币个数 。如果没有任何一种硬币组合能组成总金额，返回 -1 。

你可以认为每种硬币的数量是无限的。

示例 1：
输入：coins = [1, 2, 5], amount = 11
输出：3
解释：11 = 5 + 5 + 1

示例 2：
输入：coins = [2], amount = 3
输出：-1

示例 3：
输入：coins = [1], amount = 0
输出：0

提示：
1 <= coins.length <= 12
1 <= coins[i] <= 2^31 - 1
0 <= amount <= 10^4
"""

from collections import deque
from typing import List


# 解法一：完全背包一维 DP（正序遍历容量允许同面额复用，时间 O(n * amount)，空间 O(amount)）
class Solution:
    def coinChange(self, coins: List[int], amount: int) -> int:
        inf = amount + 1
        dp = [inf] * (amount + 1)
        dp[0] = 0
        for c in coins:
            if c > amount:
                continue
            for s in range(c, amount + 1):
                if dp[s - c] + 1 < dp[s]:
                    dp[s] = dp[s - c] + 1
        return -1 if dp[amount] == inf else dp[amount]


# 解法二：无权图最短路 BFS（每一步加一枚硬币，首次抵达 amount 即最少枚数，最优步数少时极快）
class SolutionBFS:
    def coinChange(self, coins: List[int], amount: int) -> int:
        if amount == 0:
            return 0
        valid = sorted({c for c in coins if c <= amount}, reverse=True)
        visited = [False] * (amount + 1)
        visited[0] = True
        q = deque([(0, 0)])

        while q:
            cur, step = q.popleft()
            for c in valid:
                nxt = cur + c
                if nxt == amount:
                    return step + 1
                if nxt < amount and not visited[nxt]:
                    visited[nxt] = True
                    q.append((nxt, step + 1))
        return -1
