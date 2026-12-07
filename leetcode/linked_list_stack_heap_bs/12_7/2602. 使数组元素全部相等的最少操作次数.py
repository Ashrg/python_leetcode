""" 
2602. 使数组元素全部相等的最少操作次数
尝试过
中等
相关标签
premium lock icon
相关企业
提示
给你一个正整数数组 nums 。

同时给你一个长度为 m 的整数数组 queries 。第 i 个查询中，你需要将 nums 中所有元素变成 queries[i] 。你可以执行以下操作 任意 次：

将数组里一个元素 增大 或者 减小 1 。
请你返回一个长度为 m 的数组 answer ，其中 answer[i]是将 nums 中所有元素变成 queries[i] 的 最少 操作次数。

注意，每次查询后，数组变回最开始的值。

 

示例 1：

输入：nums = [3,1,6,8], queries = [1,5]
输出：[14,10]
解释：第一个查询，我们可以执行以下操作：
- 将 nums[0] 减小 2 次，nums = [1,1,6,8] 。
- 将 nums[2] 减小 5 次，nums = [1,1,1,8] 。
- 将 nums[3] 减小 7 次，nums = [1,1,1,1] 。
第一个查询的总操作次数为 2 + 5 + 7 = 14 。
第二个查询，我们可以执行以下操作：
- 将 nums[0] 增大 2 次，nums = [5,1,6,8] 。
- 将 nums[1] 增大 4 次，nums = [5,5,6,8] 。
- 将 nums[2] 减小 1 次，nums = [5,5,5,8] 。
- 将 nums[3] 减小 3 次，nums = [5,5,5,5] 。
第二个查询的总操作次数为 2 + 4 + 1 + 3 = 10 。
示例 2：

输入：nums = [2,9,6,3], queries = [10]
输出：[20]
解释：我们可以将数组中所有元素都增大到 10 ，总操作次数为 8 + 1 + 4 + 7 = 20 。
"""
#暴力 会超时
class Solution:
    def minOperations(self, nums: list[int], queries: list[int]) -> list[int]:
        l = len(queries)
        ans = [0]*l
        
        for n in range(l):
            i = queries[n]
            for x in nums:
                ans[n] += abs(x - i)
        
        return ans

#考虑分块 nums的顺序不影响结果 实际只需要知道比查询值小的部分的和以及数目 以及大的部分的的和与数目 先排序 再拆分 然后通过二分查找找下标
#注意 此题性能优化主要在于如何算这个和 直接调用sum函数对切块求和与暴力解法实际没区别 优化点就在求前缀和上 考虑到prefix[i] = prefix[i - 1] + nums[i]
#一次对nums的遍历即可得到一个prefix list 不需要每次都重新进行一遍累加
from collections import bisect_left
class Solution:
    def minOperations(self, nums: list[int], queries: list[int]) -> list[int]:
        nums.sort()
        n = len(nums)

        prefix = [0]
        for x in nums:
            prefix.append(prefix[-1] + x)
        #        prefix = list(accumulate(nums, initial=0))

        ans = []
        for q in queries:
            idx = bisect_left(nums,q)

            left_operations = q*idx - prefix[idx]

            right_operations = (prefix[n] - prefix[idx]) - q*(n - idx)

            ans.append(left_operations + right_operations)
        return ans


#不用二分查找的方法 两个数组都排序 用指针记录位置 循环中维护的部分更多
class Solution:
    def minOperations(self, nums: list[int], queries: list[int]) -> list[int]:
        n, m = len(nums), len(queries)
        ans = [0] * m
        
        # 1. 将查询与原始下标绑定并按查询值升序排列（离线处理）
        sorted_queries = sorted((q, i) for i, q in enumerate(queries))
        nums.sort()
        
        last = 0          # 上一次的查询值
        pre = sum(nums)   # 右侧（> q）所有元素的总和，初始为全部元素之和
        j = 0             # 指针：指向第一个 > q 的元素（即 <= q 的元素个数）
        p = 0             # 左侧（<= q）所有元素变为 q 所需的总操作次数
        
        for q, idx in sorted_queries:
            # 2. 老成员补差价：左侧已有的 j 个元素，目标值从 last 涨到 q
            p += j * (q - last)
            
            # 3. 新成员入列：将新满足 <= q 的元素从右侧划归到左侧
            while j < n and nums[j] <= q:
                pre -= nums[j]
                p += q - nums[j]
                j += 1
            
            # 4. 左侧代价 p + 右侧代价 (pre - (n - j) * q)，填回原始下标
            ans[idx] = p + pre - (n - j) * q
            last = q
            
        return ans
