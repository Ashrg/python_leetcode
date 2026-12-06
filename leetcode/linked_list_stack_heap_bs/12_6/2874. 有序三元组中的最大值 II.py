""" 
2874. 有序三元组中的最大值 II
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个下标从 0 开始的整数数组 nums 。

请你从所有满足 i < j < k 的下标三元组 (i, j, k) 中，找出并返回下标三元组的最大值。如果所有满足条件的三元组的值都是负数，则返回 0 。

下标三元组 (i, j, k) 的值等于 (nums[i] - nums[j]) * nums[k] 。

 

示例 1：

输入：nums = [12,6,1,2,7]
输出：77
解释：下标三元组 (0, 2, 4) 的值是 (nums[0] - nums[2]) * nums[4] = 77 。
可以证明不存在值大于 77 的有序下标三元组。
示例 2：

输入：nums = [1,10,3,4,19]
输出：133
解释：下标三元组 (1, 2, 4) 的值是 (nums[1] - nums[2]) * nums[4] = 133 。
可以证明不存在值大于 133 的有序下标三元组。 
示例 3：

输入：nums = [1,2,3]
输出：0
解释：唯一的下标三元组 (0, 1, 2) 的值是一个负数，(nums[0] - nums[1]) * nums[2] = -3 。因此，答案是 0 。
"""
#对于固定的j 就是需要找nums[i]和nums[k]的最大值
class Solution:
    def maximumTripletValue(self, nums: list[int]) -> int:
        n = len(nums)
        suf_max = [0]*n
        suf_max[n- 1] = nums[n- 1]
        for i in range(n-2,-1,-1):
            suf_max[i] = max(suf_max[i + 1],nums[i])
        prev_max = [0]*n 
        prev_max[0]  = nums[0]
        for i in range(1,n):
            prev_max[i] = max(prev_max[i-1],nums[i])
        
        ans = 0
        for i in range(1,n-1):
            ans = max(ans, suf_max[i+1]*(prev_max[i-1] - nums[i]))
        
        return ans

#用枚举右 维护左的思路来考虑 左是任意i<j nums[i] - nums[j]最大值 遍历k找到最大nums[k]即可
def maximumTripletValue(self, nums: list[int]) -> int:
    max_diff = ans = pre_max = 0
    for x in nums:
        ans = max(ans, max_diff*x)
        max_diff = max(max_diff, pre_max - x)
        pre_max = max(pre_max, x) #pre_max的更新不会影响max_diff: pre_pre_max - x < updated_pre_max - x 是一定成立的
    
    return ans
