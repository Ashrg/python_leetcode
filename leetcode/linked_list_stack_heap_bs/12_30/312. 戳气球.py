"""
312. 戳气球
困难
有 n 个气球，编号为0 到 n - 1，每个气球上都标有一个数字，这些数字存在数组 nums 中。

现在要求你戳破所有的气球。戳破第 i 个气球，你可以获得 nums[i - 1] * nums[i] * nums[i + 1] 枚硬币。 这里的 i - 1 和 i + 1 代表和 i 相邻的两个气球的序号。如果 i - 1或 i + 1 超出了数组的边界，那么就当它是一个数字为 1 的气球。

求所能获得硬币的最大数量。

示例 1：
输入：nums = [3,1,5,8]
输出：167
解释：
nums = [3,1,5,8] --> [3,5,8] --> [3,8] --> [8] --> []
coins =  3*1*5    +   3*5*8   +  1*3*8  + 1*8*1 = 167

示例 2：
输入：nums = [1,5]
输出：10

提示：
n == nums.length
1 <= n <= 300
0 <= nums[i] <= 100
"""

from functools import lru_cache
from typing import List


# 解法一：区间 DP 逆向思维（枚举开区间 (i, j) 内最后戳破的气球 k，时间 O(n^3)，空间 O(n^2)）
class Solution:
    def maxCoins(self, nums: List[int]) -> int:
        val = [1] + nums + [1]
        m = len(val)
        # dp[i][j] 表示戳破开区间 (i, j) 内全部气球能获得的最大硬币数
        dp = [[0] * m for _ in range(m)]

        for i in range(m - 3, -1, -1):
            vi = val[i]
            dpi = dp[i]
            for j in range(i + 2, m):
                vi_vj = vi * val[j]
                best = 0
                for k in range(i + 1, j):
                    cur = dpi[k] + dp[k][j] + vi_vj * val[k]
                    if cur > best:
                        best = cur
                dpi[j] = best
        return dp[0][m - 1]


# 解法二：自顶向下记忆化搜索（思路与递推一致，更利于面试先快速写出正确转移）
class SolutionMemo:
    def maxCoins(self, nums: List[int]) -> int:
        val = [1] + nums + [1]

        @lru_cache(maxsize=None)
        def dfs(i: int, j: int) -> int:
            if j - i <= 1:
                return 0
            vi_vj = val[i] * val[j]
            return max(
                dfs(i, k) + dfs(k, j) + vi_vj * val[k]
                for k in range(i + 1, j)
            )

        return dfs(0, len(val) - 1)
