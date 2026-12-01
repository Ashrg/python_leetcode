""" 
3795. 不同元素和至少为 K 的最短子数组长度

给你一个整数数组 nums 和一个整数 k。

返回一个 子数组 的 最小 长度，使得该子数组中出现的 不同 值之和（每个值只计算一次）至少 为 k。如果不存在这样的子数组，则返回 -1。

子数组 是数组中一个连续的 非空 元素序列。

 

示例 1：

输入： nums = [2,2,3,1], k = 4

输出： 2

解释：

子数组 [2, 3] 具有不同的元素 {2, 3}，它们的和为 2 + 3 = 5，这至少为 k = 4。因此，答案是 2。

示例 2：

输入： nums = [3,2,3,4], k = 5

输出： 2

解释：

子数组 [3, 2] 具有不同的元素 {3, 2}，它们的和为 3 + 2 = 5，这至少为 k = 5。因此，答案是 2。

示例 3：

输入： nums = [5,5,4], k = 5

输出： 1

解释：

子数组 [5] 具有不同的元素 {5}，它们的和为 5，这 至少 为 k = 5。因此，答案是 1。

 

提示：

1 <= nums.length <= 105
1 <= nums[i] <= 105
1 <= k <= 109
"""

class Solution:
    def minLength(self, nums: List[int], k: int) -> int:
        left = 0
        ans = len(nums) + 1
        sum1 = 0
        out = 0
        num_dict = {}
     
        for right, num in enumerate(nums):
            if num not in num_dict:
                sum1 += num

            num_dict[num] = num_dict.get(num, 0) + 1 
            while sum1 >= k:
                ans = min(ans, right - left + 1)
                out = nums[left]
                num_dict[out] -= 1
                if num_dict[out] == 0:
                    sum1 -= out
                if num_dict[out] == 0:
                    del num_dict[out]
                left += 1
         
        return -1 if ans == len(nums)+1 else ans