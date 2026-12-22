"""
347. 前 K 个高频元素
中等
给你一个整数数组 nums 和一个整数 k ，请你返回其中出现频率前 k 高的元素。你可以按 任意顺序 返回答案。

示例 1：
输入：nums = [1,1,1,2,2,3], k = 2
输出：[1,2]

示例 2：
输入：nums = [1], k = 1
输出：[1]

示例 3：
输入：nums = [1,2,1,2,1,2,3,1,3,2], k = 2
输出：[1,2]

提示：
1 <= nums.length <= 10^5
-10^4 <= nums[i] <= 10^4
k 的取值范围是 [1, 数组中不相同的元素的个数]
题目数据保证答案唯一，换句话说，数组中前 k 个高频元素的集合是唯一的。

进阶：你所设计算法的时间复杂度 必须 优于 O(n log n) ，其中 n 是数组大小。
"""

from collections import Counter
import heapq
import random
from typing import List


# 解法一：哈希计数 + 大小为 k 的最小堆（面试最稳健通用，时间 O(n log k)，空间 O(n)）
class Solution:
    def topKFrequent(self, nums: List[int], k: int) -> List[int]:
        cnt = Counter(nums)
        h = []
        for x, freq in cnt.items():
            if len(h) < k:
                heapq.heappush(h, (freq, x))
            elif freq > h[0][0]:
                heapq.heapreplace(h, (freq, x))
        return [x for _, x in h]


# 解法二：桶排序（频率上限为 n，按频率建桶倒序收集，严格时间 O(n)，空间 O(n)）
class SolutionBucket:
    def topKFrequent(self, nums: List[int], k: int) -> List[int]:
        cnt = Counter(nums)
        max_freq = max(cnt.values())
        buckets = [[] for _ in range(max_freq + 1)]
        for x, freq in cnt.items():
            buckets[freq].append(x)

        ans = []
        for freq in range(max_freq, 0, -1):
            ans.extend(buckets[freq])
            if len(ans) >= k:
                return ans[:k]
        return ans


# 解法三：按频次快速选择（平均时间 O(n)，空间 O(n)）
class SolutionQuickSelect:
    def topKFrequent(self, nums: List[int], k: int) -> List[int]:
        items = list(Counter(nums).items())
        target = len(items) - k
        lo, hi = 0, len(items) - 1
        while lo <= hi:
            pivot = items[random.randint(lo, hi)][1]
            lt, i, gt = lo, lo, hi
            while i <= gt:
                if items[i][1] < pivot:
                    items[lt], items[i] = items[i], items[lt]
                    lt += 1
                    i += 1
                elif items[i][1] > pivot:
                    items[i], items[gt] = items[gt], items[i]
                    gt -= 1
                else:
                    i += 1
            if target < lt:
                hi = lt - 1
            elif target > gt:
                lo = gt + 1
            else:
                break
        return [x for x, _ in items[target:]]
