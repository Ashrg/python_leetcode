"""1004. 最大连续1的个数 III
已解答
中等
相关标签
premium lock icon
相关企业
提示
给定一个二进制数组 nums 和一个整数 k，假设最多可以翻转 k 个 0 ，则返回执行操作后 数组中连续 1 的最大个数 。

 

示例 1：

输入：nums = [1,1,1,0,0,0,1,1,1,1,0], K = 2
输出：6
解释：[1,1,1,0,0,1,1,1,1,1,1]
粗体数字从 0 翻转到 1，最长的子数组长度为 6。
示例 2：

输入：nums = [0,0,1,1,0,0,1,1,1,0,1,1,0,0,0,1,1,1,1], K = 3
输出：10
解释：[0,0,1,1,1,1,1,1,1,1,1,1,0,0,0,1,1,1,1]
粗体数字从 0 翻转到 1，最长的子数组长度为 10。
 

提示：

1 <= nums.length <= 105
nums[i] 不是 0 就是 1
0 <= k <= nums.lengt
"""

class Solution:
    def longestOnes(self, nums: list[int], k: int) -> int:
        #找一个最多含有k个0 的最长滑动窗口长度
        cnt0 = 0
        left = ans = 0

        for right, num in enumerate(nums):
                if num == 0:
                    cnt0 += 1
                
                while cnt0 > k:
                    out = nums[left]
                    if out == 0:
                        cnt0 -= 1
                    left += 1
                ans = max(ans, right - left + 1)
        
        return ans
