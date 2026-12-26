"""
315. 计算右侧小于当前元素的个数
困难
给你一个整数数组 nums ，按要求返回一个新数组 counts 。数组 counts 有该性质： counts[i] 的值是  nums[i] 右侧小于 nums[i] 的元素的数量。

示例 1：
输入：nums = [5,2,6,1]
输出：[2,1,1,0]
解释：
5 的右侧有 2 个更小的元素 (2 和 1)
2 的右侧仅有 1 个更小的元素 (1)
6 的右侧有 1 个更小的元素 (1)
1 的右侧有 0 个更小的元素

示例 2：
输入：nums = [-1]
输出：[0]

示例 3：
输入：nums = [-1,-1]
输出：[0,0]

提示：
1 <= nums.length <= 10^5
-10^4 <= nums[i] <= 10^4
"""

import bisect
from typing import List


# 解法一：离散化 + 树状数组（倒序遍历，查 [1, rank-1] 前缀和并单点 +1，时间 O(n log n)，空间 O(n)）
class Solution:
    def countSmaller(self, nums: List[int]) -> List[int]:
        vals = sorted(set(nums))
        m = len(vals)
        tree = [0] * (m + 1)

        def add(i: int) -> None:
            while i <= m:
                tree[i] += 1
                i += i & -i

        def query(i: int) -> int:
            s = 0
            while i > 0:
                s += tree[i]
                i &= i - 1
            return s

        ans = [0] * len(nums)
        for idx in range(len(nums) - 1, -1, -1):
            rank = bisect.bisect_left(vals, nums[idx]) + 1
            ans[idx] = query(rank - 1)
            add(rank)
        return ans


# 解法二：归并排序分治（对下标数组做升序归并，左侧元素出列时累加右侧已出列个数，时间 O(n log n)）
class SolutionMergeSort:
    def countSmaller(self, nums: List[int]) -> List[int]:
        n = len(nums)
        ans = [0] * n
        idx = list(range(n))
        tmp = [0] * n

        def sort(lo: int, hi: int) -> None:
            if lo >= hi:
                return
            mid = (lo + hi) // 2
            sort(lo, mid)
            sort(mid + 1, hi)

            i, j, k = lo, mid + 1, lo
            while i <= mid and j <= hi:
                # 严格小于才先出右半，确保 nums[idx[i]] 累加的是右侧严格更小的数量
                if nums[idx[i]] <= nums[idx[j]]:
                    ans[idx[i]] += j - (mid + 1)
                    tmp[k] = idx[i]
                    i += 1
                else:
                    tmp[k] = idx[j]
                    j += 1
                k += 1
            while i <= mid:
                ans[idx[i]] += j - (mid + 1)
                tmp[k] = idx[i]
                i += 1
                k += 1
            while j <= hi:
                tmp[k] = idx[j]
                j += 1
                k += 1
            idx[lo : hi + 1] = tmp[lo : hi + 1]

        sort(0, n - 1)
        return ans
