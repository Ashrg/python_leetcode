"""
1438. 绝对差不超过限制的最长连续子数组
中等
给你一个整数数组 nums ，和一个表示限制的整数 limit，请你返回最长连续子数组的长度，该子数组中的任意两个元素之间的绝对差必须小于或者等于 limit 。

如果不存在满足条件的子数组，则返回 0 。

示例 1：
输入：nums = [8,2,4,7], limit = 4
输出：2

示例 2：
输入：nums = [10,1,2,4,7,2], limit = 5
输出：4

示例 3：
输入：nums = [4,2,2,2,4,4,2,2], limit = 0
输出：3

提示：
1 <= nums.length <= 10^5
1 <= nums[i] <= 10^9
0 <= limit <= 10^9
"""

from collections import deque
import heapq
from typing import List


# 解法一：滑动窗口 + 双单调队列（分别维护窗口最大、最小值，时间 O(n)，空间 O(n)）
class Solution:
    def longestSubarray(self, nums: List[int], limit: int) -> int:
        min_q, max_q = deque(), deque()
        left = 0
        ans = 0
        for right, x in enumerate(nums):
            while min_q and nums[min_q[-1]] >= x:
                min_q.pop()
            min_q.append(right)
            while max_q and nums[max_q[-1]] <= x:
                max_q.pop()
            max_q.append(right)

            while nums[max_q[0]] - nums[min_q[0]] > limit:
                left += 1
                if min_q[0] < left:
                    min_q.popleft()
                if max_q[0] < left:
                    max_q.popleft()
            ans = max(ans, right - left + 1)
        return ans


# 解法二：滑动窗口 + 双堆懒删除（无需手写单调性维护，时间 O(n log n)，空间 O(n)）
class SolutionTwoHeaps:
    def longestSubarray(self, nums: List[int], limit: int) -> int:
        min_h, max_h = [], []
        left = 0
        ans = 0
        for right, x in enumerate(nums):
            heapq.heappush(min_h, (x, right))
            heapq.heappush(max_h, (-x, right))
            while -max_h[0][0] - min_h[0][0] > limit:
                left += 1
                while min_h[0][1] < left:
                    heapq.heappop(min_h)
                while max_h[0][1] < left:
                    heapq.heappop(max_h)
            ans = max(ans, right - left + 1)
        return ans
