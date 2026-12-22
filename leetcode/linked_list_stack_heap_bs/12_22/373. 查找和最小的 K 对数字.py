"""
373. 查找和最小的 K 对数字
中等
给定两个以 非递减顺序排列 的整数数组 nums1 和 nums2 , 以及一个整数 k 。

定义一对值 (u,v)，其中第一个元素来自 nums1，第二个元素来自 nums2 。

请找到和最小的 k 个数对 (u1,v1), (u2,v2) ... (uk,vk) 。

示例 1:
输入: nums1 = [1,7,11], nums2 = [2,4,6], k = 3
输出: [1,2],[1,4],[1,6]
解释: 返回序列中的前 3 对数：
     [1,2],[1,4],[1,6],[7,2],[7,4],[11,2],[7,6],[11,4],[11,6]

示例 2:
输入: nums1 = [1,1,2], nums2 = [1,2,3], k = 2
输出: [1,1],[1,1]
解释: 返回序列中的前 2 对数：
     [1,1],[1,1],[1,2],[2,1],[1,2],[2,2],[1,3],[1,3],[2,3]

提示:
1 <= nums1.length, nums2.length <= 10^5
-10^9 <= nums1[i], nums2[i] <= 10^9
nums1 和 nums2 均为 升序排列
1 <= k <= 10^4
k <= nums1.length * nums2.length
"""

import heapq
from typing import List


# 解法一：最小堆多路归并（无 visited 按需扩展，时间 O(k log min(k, m))，空间 O(min(k, m))）
class Solution:
    def kSmallestPairs(self, nums1: List[int], nums2: List[int], k: int) -> List[List[int]]:
        m, n = len(nums1), len(nums2)
        h = [(nums1[0] + nums2[0], 0, 0)]
        ans = []
        while h and len(ans) < k:
            _, i, j = heapq.heappop(h)
            ans.append([nums1[i], nums2[j]])
            # 仅在 j == 0 时向下开启新行 (i+1, 0)，避免同一格子被重复入堆
            if j == 0 and i + 1 < m:
                heapq.heappush(h, (nums1[i + 1] + nums2[0], i + 1, 0))
            if j + 1 < n:
                heapq.heappush(h, (nums1[i] + nums2[j + 1], i, j + 1))
        return ans


# 解法二：最小堆预入首列（把每个 nums1[i] 视为一路有序序列，时间 O(k log min(k, m))）
class SolutionInitCol:
    def kSmallestPairs(self, nums1: List[int], nums2: List[int], k: int) -> List[List[int]]:
        m, n = len(nums1), len(nums2)
        h = [(nums1[i] + nums2[0], i, 0) for i in range(min(m, k))]
        heapq.heapify(h)
        ans = []
        while h and len(ans) < k:
            _, i, j = heapq.heappop(h)
            ans.append([nums1[i], nums2[j]])
            if j + 1 < n:
                heapq.heappush(h, (nums1[i] + nums2[j + 1], i, j + 1))
        return ans


# 解法三：二分第 k 小的数对和 + 双指针收集（时间 O((m + n) log U + k)，空间 O(1) 额外）
class SolutionBinarySearch:
    def kSmallestPairs(self, nums1: List[int], nums2: List[int], k: int) -> List[List[int]]:
        m, n = len(nums1), len(nums2)

        def count_le(target: int) -> int:
            cnt = 0
            j = n - 1
            for i in range(m):
                while j >= 0 and nums1[i] + nums2[j] > target:
                    j -= 1
                if j < 0:
                    break
                cnt += j + 1
                if cnt >= k:
                    return cnt
            return cnt

        lo, hi = nums1[0] + nums2[0], nums1[-1] + nums2[-1]
        while lo < hi:
            mid = (lo + hi) // 2
            if count_le(mid) >= k:
                hi = mid
            else:
                lo = mid + 1
        pair_sum = lo

        ans = []
        # 1. 先收集所有严格小于 pair_sum 的数对（总数必然 < k）
        for i in range(m):
            if nums1[i] + nums2[0] >= pair_sum:
                break
            for j in range(n):
                if nums1[i] + nums2[j] < pair_sum:
                    ans.append([nums1[i], nums2[j]])
                else:
                    break

        # 2. 再补充和恰好等于 pair_sum 的数对直至凑满 k 个
        j = n - 1
        for i in range(m):
            while j >= 0 and nums1[i] + nums2[j] > pair_sum:
                j -= 1
            p = j
            while p >= 0 and nums1[i] + nums2[p] == pair_sum and len(ans) < k:
                ans.append([nums1[i], nums2[p]])
                p -= 1
            if len(ans) == k:
                break
        return ans
