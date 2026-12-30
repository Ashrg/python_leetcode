"""
416. 分割等和子集
中等
给你一个 只包含正整数 的 非空 数组 nums 。请你判断是否可以将这个数组分割成两个子集，使得两个子集的元素和相等。

示例 1：
输入：nums = [1,5,11,5]
输出：true
解释：数组可以分割成 [1, 5, 5] 和 [11] 。

示例 2：
输入：nums = [1,2,3,5]
输出：false
解释：数组不能分割成两个元素和相等的子集。

提示：
1 <= nums.length <= 200
1 <= nums[i] <= 100
"""

from typing import List


# 解法一：0-1 背包一维空间压缩（倒序遍历容量防重复选，时间 O(n * S)，空间 O(S)）
class Solution:
    def canPartition(self, nums: List[int]) -> bool:
        total = sum(nums)
        if total & 1:
            return False
        target = total >> 1
        if max(nums) > target:
            return False

        dp = [False] * (target + 1)
        dp[0] = True
        cur_max = 0
        for x in nums:
            # 只需枚举到当前已能凑出的最大和，常数剪枝
            cur_max = min(target, cur_max + x)
            for s in range(cur_max, x - 1, -1):
                if dp[s - x]:
                    dp[s] = True
            if dp[target]:
                return True
        return dp[target]


# 解法二：大整数位运算 Bitset 优化（位级并行转移，时间 O(n * S / w)，Python 实测极快）
class SolutionBitset:
    def canPartition(self, nums: List[int]) -> bool:
        total = sum(nums)
        if total & 1:
            return False
        target = total >> 1
        bits = 1
        mask = (1 << (target + 1)) - 1
        for x in nums:
            bits = (bits | (bits << x)) & mask
            if (bits >> target) & 1:
                return True
        return False
