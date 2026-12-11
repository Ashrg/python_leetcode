""" 
3914. 使数组非递减需要的最小累计值

给你一个长度为 n 的整数数组 nums。

一次操作中，你可以选择任意一个 子数组 nums[l..r]，并将该 子数组 中的每个元素都增加 x，其中 x 可以是任意正整数。

返回使数组变为 非递减 所需的所有操作中，所选 x 的值之和可能达到的 最小值。

如果对于所有 0 <= i < n - 1，都有 nums[i] <= nums[i + 1]，则称数组是 非递减 的。

子数组 是数组中一个连续、 非空 的元素序列。

 

示例 1：

输入： nums = [3,3,2,1]

输出： 2

解释：

一种最优操作方案为：

选择子数组 [2..3]，并增加 x = 1，得到 [3, 3, 3, 2]
选择子数组 [3..3]，并增加 x = 1，得到 [3, 3, 3, 3]
数组变为非递减，所选 x 的总和为 1 + 1 = 2。

示例 2：

输入： nums = [5,1,2,3]

输出： 4

解释：

一种最优操作方案为：

选择子数组 [1..3]，并增加 x = 4，得到 [5, 5, 6, 7]
数组变为非递减，所选 x 的总和为 4。


"""
#本题比较简单 直接能想到的解法好像不太有差分的感觉 
class Solution:
    def minOperations(self, nums: list[int]) -> int:
        ans = 0
        for i in range(1, len(nums)):
            if nums[i] < nums[i - 1]:
                ans += nums[i -1] - nums[i]
        
        return ans

#按照模版差分写法:
class Solution:
    def minOperations(self, nums: list[int]) -> int:
        n = len(nums)
        # 第一步：显式构造原数组的差分数组 diff
        # diff[i] 表示 nums[i] 比前一个数大多少
        diff = [0] * n
        diff[0] = nums[0]
        for i in range(1, n):
            diff[i] = nums[i] - nums[i - 1]
            
        # 目标翻译：原数组非递减 <==> diff[1..n-1] 全部 >= 0（没有负数）
        
        ans = 0
        # 第二步：像前几题一样，用 diff[l] += x 和 diff[r+1] -= x 来消除负数
        for i in range(1, n):
            if diff[i] < 0:
                x = -diff[i]      # 需要补齐的正数
                ans += x
                
                # 选择区间 [i, n - 1]（一直拉到数组最末尾）
                diff[i] += x      # 左端点加 x，刚好把负数填平为 0
                # 右端点是 n - 1，它的下一位 n 已经越界在数组外面了，
                
        return ans