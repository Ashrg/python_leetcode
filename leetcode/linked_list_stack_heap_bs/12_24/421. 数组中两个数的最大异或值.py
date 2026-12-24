"""
421. 数组中两个数的最大异或值
中等
给你一个整数数组 nums ，返回 nums[i] XOR nums[j] 的最大运算结果，其中 0 <= i <= j < n 。

示例 1：
输入：nums = [3,10,5,25,2,8]
输出：28
解释：最大运算结果是 5 XOR 25 = 28.

示例 2：
输入：nums = [14,70,53,83,49,91,36,80,92,51,66,70]
输出：127

提示：
1 <= nums.length <= 2 * 10^5
0 <= nums[i] <= 2^31 - 1
"""

from typing import List


# 解法一：高位到低位贪心 + 哈希集合试探（两数之和思想，时间 O(n log M)，空间 O(n)，Python 最快）
class Solution:
    def findMaximumXOR(self, nums: List[int]) -> int:
        ans = 0
        mask = 0
        high_bit = max(nums).bit_length() - 1
        for bit in range(high_bit, -1, -1):
            mask |= 1 << bit
            # 试探当前位能否置 1：是否存在前缀 a ^ b == new_ans
            new_ans = ans | (1 << bit)
            seen = set()
            for x in nums:
                prefix = x & mask
                if (prefix ^ new_ans) in seen:
                    ans = new_ans
                    break
                seen.add(prefix)
        return ans


# 解法二：0-1 字典树（Bitwise Trie 经典模板，易扩展到离线范围/阈值异或查询，时间 O(n log M)）
class SolutionBitTrie:
    def findMaximumXOR(self, nums: List[int]) -> int:
        high_bit = max(nums).bit_length() - 1
        if high_bit < 0:
            return 0
        root = [None, None]
        ans = 0

        for x in nums:
            # 1. 插入当前数（先插后查，自然兼容 i == j 的单元素情况）
            node = root
            for bit in range(high_bit, -1, -1):
                b = (x >> bit) & 1
                if node[b] is None:
                    node[b] = [None, None]
                node = node[b]

            # 2. 从高位到低位尽量走相反比特分支
            node = root
            cur = 0
            for bit in range(high_bit, -1, -1):
                b = (x >> bit) & 1
                if node[b ^ 1] is not None:
                    cur |= 1 << bit
                    node = node[b ^ 1]
                else:
                    node = node[b]
            if cur > ans:
                ans = cur
        return ans
