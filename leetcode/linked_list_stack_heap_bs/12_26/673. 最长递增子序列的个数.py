"""
673. 最长递增子序列的个数
中等
给定一个未排序的整数数组 nums ， 返回最长递增子序列的个数 。

注意 这个数列必须是 严格 递增的。

示例 1:
输入: [1,3,5,4,7]
输出: 2
解释: 有两个最长递增子序列，分别是 [1, 3, 4, 7] 和 [1, 3, 5, 7]。

示例 2:
输入: [2,2,2,2,2]
输出: 5
解释: 最长递增子序列的长度是1，并且存在5个子序列的长度为1，因此输出5。

提示:
1 <= nums.length <= 2000
-10^6 <= nums[i] <= 10^6
"""

import bisect
from typing import List


# 解法一：离散化 + 树状数组优化 DP（维护前缀最大长度与对应方案数，时间 O(n log n)，空间 O(n)）
class Solution:
    def findNumberOfLIS(self, nums: List[int]) -> int:
        vals = sorted(set(nums))
        m = len(vals)
        tree_len = [0] * (m + 1)
        tree_cnt = [0] * (m + 1)

        def merge(l1: int, c1: int, l2: int, c2: int):
            if l1 > l2:
                return l1, c1
            if l2 > l1:
                return l2, c2
            return l1, c1 + c2

        def query(i: int):
            best_l, best_c = 0, 0
            while i > 0:
                best_l, best_c = merge(best_l, best_c, tree_len[i], tree_cnt[i])
                i &= i - 1
            return best_l, best_c

        def update(i: int, length: int, count: int) -> None:
            while i <= m:
                tree_len[i], tree_cnt[i] = merge(tree_len[i], tree_cnt[i], length, count)
                i += i & -i

        for x in nums:
            rank = bisect.bisect_left(vals, x) + 1
            prev_l, prev_c = query(rank - 1)
            update(rank, prev_l + 1, prev_c if prev_l > 0 else 1)

        return query(m)[1]


# 解法二：经典一维动态规划（基线方案，dp[i] 存长度、cnt[i] 存个数，时间 O(n^2)，空间 O(n)）
class SolutionDP:
    def findNumberOfLIS(self, nums: List[int]) -> int:
        n = len(nums)
        dp = [1] * n
        cnt = [1] * n
        max_len = 1

        for i in range(n):
            for j in range(i):
                if nums[j] < nums[i]:
                    if dp[j] + 1 > dp[i]:
                        dp[i] = dp[j] + 1
                        cnt[i] = cnt[j]
                    elif dp[j] + 1 == dp[i]:
                        cnt[i] += cnt[j]
            if dp[i] > max_len:
                max_len = dp[i]

        return sum(c for l, c in zip(dp, cnt) if l == max_len)
