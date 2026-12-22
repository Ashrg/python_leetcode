"""
215. 数组中的第K个最大元素
中等
给定整数数组 nums 和整数 k，请返回数组中第 k 个最大的元素。

请注意，你需要找的是数组排序后的第 k 个最大的元素，而不是第 k 个不同的元素。

你必须设计并实现时间复杂度为 O(n) 的算法解决此问题。

示例 1:
输入: [3,2,1,5,6,4], k = 2
输出: 5

示例 2:
输入: [3,2,3,1,2,4,5,5,6], k = 4
输出: 4

提示：
1 <= k <= nums.length <= 10^5
-10^4 <= nums[i] <= 10^4
"""

import heapq
import random
from typing import List


# 解法一：随机三路快速选择（满足 O(n) 期望时间，空间 O(1)，抗大量重复元素退化）
class Solution:
    def findKthLargest(self, nums: List[int], k: int) -> int:
        target = len(nums) - k
        lo, hi = 0, len(nums) - 1
        while lo <= hi:
            pivot = nums[random.randint(lo, hi)]
            # 三路划分：[lo, lt) < pivot, [lt, gt] == pivot, (gt, hi] > pivot
            lt, i, gt = lo, lo, hi
            while i <= gt:
                if nums[i] < pivot:
                    nums[lt], nums[i] = nums[i], nums[lt]
                    lt += 1
                    i += 1
                elif nums[i] > pivot:
                    nums[i], nums[gt] = nums[gt], nums[i]
                    gt -= 1
                else:
                    i += 1
            if target < lt:
                hi = lt - 1
            elif target > gt:
                lo = gt + 1
            else:
                return nums[target]
        return nums[target]


# 解法二：大小为 k 的最小堆（Top-K 标准模板，适合海量数据流，时间 O(n log k)，空间 O(k)）
class SolutionHeap:
    def findKthLargest(self, nums: List[int], k: int) -> int:
        h = nums[:k]
        heapq.heapify(h)
        for x in nums[k:]:
            if x > h[0]:
                heapq.heapreplace(h, x)
        return h[0]


# 解法三：计数排序（利用值域 [-10^4, 10^4] 较小，稳定 O(n + U) 时间，空间 O(U)）
class SolutionCounting:
    def findKthLargest(self, nums: List[int], k: int) -> int:
        offset = 10000
        cnt = [0] * (2 * offset + 1)
        for x in nums:
            cnt[x + offset] += 1
        remain = k
        for v in range(len(cnt) - 1, -1, -1):
            remain -= cnt[v]
            if remain <= 0:
                return v - offset
        return 0
