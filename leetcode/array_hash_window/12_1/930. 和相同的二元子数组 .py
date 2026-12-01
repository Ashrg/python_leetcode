"""
930. 和相同的二元子数组
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个二元数组 nums ，和一个整数 goal ，请你统计并返回有多少个和为 goal 的 非空 子数组。

子数组 是数组的一段连续部分。

 

示例 1：

输入：nums = [1,0,1,0,1], goal = 2
输出：4
解释：
有 4 个满足题目要求的子数组：[1,0,1]、[1,0,1,0]、[0,1,0,1]、[1,0,1]
示例 2：

输入：nums = [0,0,0,0,0], goal = 0
输出：15
 

提示：

1 <= nums.length <= 3 * 104
nums[i] 不是 0 就是 1
0 <= goal <= nums.length  
"""
class Solution:
    def numSubarraysWithSum(self, nums: list[int], goal: int) -> int:
        #参考思路 转换为求和>=k+1的子数组与求和>=k的子数组的数量差
        #对于求>=的子数组数目 可以用不满足条件作为循环结束的条件
        ans_plus = 0
        ans = 0
        left_plus = 0
        left = 0
        sum1 = 0
        sum2 = 0
        for right, num in enumerate(nums):
            sum1 += num
            sum2 += num
            while left <= right and sum1 >= goal+1:
                sum1 -= nums[left_plus]
                left_plus += 1
            ans_plus += left_plus

            while left <= right and sum2 >= goal:
                sum2 -= nums[left]
                left += 1
            ans += left 

        return ans - ans_plus 


