""" 
2364. 统计坏数对的数目

给你一个下标从 0 开始的整数数组 nums 。如果 i < j 且 j - i != nums[j] - nums[i] ，那么我们称 (i, j) 是一个 坏数对 。

请你返回 nums 中 坏数对 的总数目。

 

示例 1：

输入：nums = [4,1,3,3]
输出：5
解释：数对 (0, 1) 是坏数对，因为 1 - 0 != 1 - 4 。
数对 (0, 2) 是坏数对，因为 2 - 0 != 3 - 4, 2 != -1 。
数对 (0, 3) 是坏数对，因为 3 - 0 != 3 - 4, 3 != -1 。
数对 (1, 2) 是坏数对，因为 2 - 1 != 3 - 1, 1 != 2 。
数对 (2, 3) 是坏数对，因为 3 - 2 != 3 - 3, 1 != 0 。
总共有 5 个坏数对，所以我们返回 5 。
示例 2：

输入：nums = [1,2,3,4,5]
输出：0
解释：没有坏数对。
 

提示：

1 <= nums.length <= 105
1 <= nums[i] <= 109
"""
#解题思路 构建一个nums[i] - i 值的哈希表 得到的结果即为所有的组合数 减去每个哈希表list里面数量的组合数之和(总数对和 - 所有的好数对和) = 坏数对和
from collections import defaultdict
import math

class Solution:
    def countBadPairs(self, nums: list[int]) -> int:
        hash_map = {}
        ans = 0

        for i, x in enumerate(nums):
            key = x - i
            if key not in hash_map:
                hash_map[key] = 0
            hash_map[key] += 1
        
        for v in hash_map.values():
            ans += math.comb(v,2)

        n = len(nums)
        all_comb = math.comb(n,2)

        return  all_comb - ans

        
#思路优化:核心 枚举右，维护左
#同样用哈希 但是对于i nums[i]-i的值对应的键里面的计数 就是下标i与左边的数字能形成的好数对的数量 一次从左到右的遍历 自然把所有的好数对数量都减去了
from math import comb
class Solution:
    def countBadPairs(self, nums: list[int]) -> int:
        ans = comb(len(nums), 2)
        cnt = defaultdict(int)
        for i, x in enumerate(nums):
            ans -= cnt[x - i]
            cnt[x - i] += 1
        return ans
