""" 
4051. 统计遥远子数组的数目
已解答
困难
相关标签
premium lock icon
相关企业
提示
给你一个整数数组 nums ，以及两个整数 goal 和 k 。

如果一个 子数组 nums[i..j] 满足其元素和与 goal 之间的 绝对差至少 为 k ，则称其为 遥远的 。

返回 遥远的 子数组的数量。

子数组 是数组中连续的非空元素序列。
"""
#暴力会超时 排序+维护查找的思路降低
class Solution:
    def distantSubarrays(self, nums: list[int], goal: int, k: int) -> int:
        st = SortedList()
        n = len(nums)
        result = n*(n+1)//2
        total = 0

        if k==0:
            return result
        
        for num in nums:
            st.add(total)
            total += num
            left = st.bisect_right(total-k-goal)
            right = st.bisect_left(total+k-goal)

            result -= right-left

        return result


from bisect import bisect_left
from itertools import accumulate

class Solution:
    def distantSubarrays(self, nums: list[int], goal: int, k: int) -> int:
        n = len(nums)
        if k <= 0:
            return n * (n + 1) // 2
            
        prefix = list(accumulate(nums, initial=0))
        # 收集所有可能用到的值进行离散化
        vals = set(prefix)
        for p in prefix:
            vals.add(p - goal - k)
            vals.add(p - goal + k)
        sorted_vals = sorted(vals)
        
        m = len(sorted_vals)
        tree = [0] * (m + 1)
        
        def add(idx: int):
            while idx <= m:
                tree[idx] += 1
                idx += idx & -idx
                
        def query(idx: int) -> int:
            s = 0
            while idx > 0:
                s += tree[idx]
                idx -= idx & -idx
            return s
            
        ans = 0
        # 插入 prefix[0] = 0
        add(bisect_left(sorted_vals, 0) + 1)
        
        for j in range(1, n + 1):
            p = prefix[j]
            idx_left = bisect_left(sorted_vals, p - goal - k) + 1
            idx_right = bisect_left(sorted_vals, p - goal + k) + 1
            
            # <= p - goal - k 的个数 + >= p - goal + k 的个数
            ans += query(idx_left) + (j - query(idx_right - 1))
            add(bisect_left(sorted_vals, p) + 1)
            
        return ans