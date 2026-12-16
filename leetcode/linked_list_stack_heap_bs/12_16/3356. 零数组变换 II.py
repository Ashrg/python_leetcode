""" 
3356. 零数组变换 II
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个长度为 n 的整数数组 nums 和一个二维数组 queries，其中 queries[i] = [li, ri, vali]。

每个 queries[i] 表示在 nums 上执行以下操作：

将 nums 中 [li, ri] 范围内的每个下标对应元素的值 最多 减少 vali。
每个下标的减少的数值可以独立选择。
零数组 是指所有元素都等于 0 的数组。

返回 k 可以取到的 最小非负 值，使得在 顺序 处理前 k 个查询后，nums 变成 零数组。如果不存在这样的 k，则返回 -1。

 

示例 1：

输入： nums = [2,0,2], queries = [[0,2,1],[0,2,1],[1,1,3]]

输出： 2

解释：

对于 i = 0（l = 0, r = 2, val = 1）：
在下标 [0, 1, 2] 处分别减少 [1, 0, 1]。
数组将变为 [1, 0, 1]。
对于 i = 1（l = 0, r = 2, val = 1）：
在下标 [0, 1, 2] 处分别减少 [1, 0, 1]。
数组将变为 [0, 0, 0]，这是一个零数组。因此，k 的最小值为 2。
"""
from bisect import bisect_left
#反向思考 累加queries 最后结果都大于等于原数组符合要求 利用二分来找最小k
class Solution:
    def minZeroArray(self, nums: list[int], queries: list[list[int]]) -> int:
        n, m = len(nums),len(queries)
        max_val = max(nums)

        max_idx = nums.index(max_val)

        #第一次剪枝 max_val达不到直接剪
        target_prefix = [0]*(m + 1)
        for i, (l,r,val) in enumerate(queries):
            cover_val = val if l <= max_idx <= r else 0
            target_prefix[i+1] = target_prefix[i] + cover_val
        if target_prefix[-1] < max_val:
            return -1
        
        def check(k):
            diff = [0]*(n + 1)
            for l,r,val in queries[:k]:
                diff[l] += val
                diff[r + 1] -= val
            
            cur = 0
            for i in range(n):
                cur += diff[i]
                if cur < nums[i]:
                    return False
            return True
        #第二次剪枝
        if not check(m):
            return -1
        
        left = bisect_left(target_prefix, max_val)
        right = m

        while left < right:
            mid = (left + right) // 2
            if check(mid):
                right = mid 
            else:
                left = mid + 1
        
        return left

#双指针 + 懒加载差分
class Solution:
    def minZeroArray(self, nums: list[int], queries: list[list[int]]) -> int:
        n = len(nums)
        diff = [0] * (n + 1)
        cur_sum = 0
        k = 0  # 已消耗的查询数量

        for i, x in enumerate(nums):
            cur_sum += diff[i]
            # 当前位置额度不够，按顺序拉取后续查询
            while cur_sum < x:
                if k == len(queries):
                    return -1
                l, r, val = queries[k]
                k += 1
                if r < i:
                    continue
                if l <= i:
                    cur_sum += val
                else:
                    diff[l] += val
                diff[r + 1] -= val
                
        return k