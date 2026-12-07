""" 
560. 和为 K 的子数组
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个整数数组 nums 和一个整数 k ，请你统计并返回 该数组中和为 k 的子数组的个数 。

子数组是数组中元素的连续非空序列。

 

示例 1：

输入：nums = [1,1,1], k = 2
输出：2
示例 2：

输入：nums = [1,2,3], k = 3
输出：2
 

提示：

1 <= nums.length <= 2 * 104
-1000 <= nums[i] <= 1000
-107 <= k <= 107

"""
#tips:多想想两数之和 
from collections import defaultdict
from itertools import accumulate
#先构造前缀和 任意sum[i,j]的值能由prefix函数的计算得到 实际要求prefix[j] - prefix[i] = k 的结果 转换回两数之和问题
class Solution:
    def subarraySum(self, nums: list[int], k: int) -> int:
        n = len(nums)

        prefix = list(accumulate(nums, initial = 0))

        #sum[i,j] = prefix[j] - prefix[i] 找差值
        seen = defaultdict(int)
        ans = 0
        for x in prefix:

            ans += seen[x - k]
            seen[x] += 1
        
        return ans

