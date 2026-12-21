"""
239. 滑动窗口最大值
困难
给你一个整数数组 nums，有一个大小为 k 的滑动窗口从数组的最左侧移动到数组的最右侧。你只可以看到在滑动窗口内的 k 个数字。滑动窗口每次只向右移动一位。

返回 滑动窗口中的最大值 。

示例 1：
输入：nums = [1,3,-1,-3,5,3,6,7], k = 3
输出：[3,3,5,5,6,7]

示例 2：
输入：nums = [1], k = 1
输出：[1]

提示：
1 <= nums.length <= 10^5
-10^4 <= nums[i] <= 10^4
1 <= k <= nums.length
"""

from collections import deque
import heapq
from typing import List


# 解法一：单调递减双端队列存下标（标准最优，时间 O(n)，空间 O(k)）
class Solution:
    def maxSlidingWindow(self, nums: List[int], k: int) -> List[int]:
        q = deque()
        ans = []
        for i, x in enumerate(nums):
            # 1. 入：保持队尾到队首单调递减
            while q and nums[q[-1]] <= x:
                q.pop()
            q.append(i)
            # 2. 出：队首滑出窗口则弹出
            if q[0] <= i - k:
                q.popleft()
            # 3. 记：窗口形成后取队首
            if i >= k - 1:
                ans.append(nums[q[0]])
        return ans


# 解法二：最大堆 + 懒删除（时间 O(n log n)，空间 O(n)，窗口动态变长时很好迁移）
class SolutionHeap:
    def maxSlidingWindow(self, nums: List[int], k: int) -> List[int]:
        h = [(-nums[i], i) for i in range(k)]
        heapq.heapify(h)
        ans = [-h[0][0]]
        for i in range(k, len(nums)):
            heapq.heappush(h, (-nums[i], i))
            while h[0][1] <= i - k:
                heapq.heappop(h)
            ans.append(-h[0][0])
        return ans


# 解法三：按 k 分块 + 前后缀最大值（无队列结构，时间 O(n)，空间 O(n)）
class SolutionPrefixSuffix:
    def maxSlidingWindow(self, nums: List[int], k: int) -> List[int]:
        n = len(nums)
        pre = [0] * n
        suf = [0] * n
        for i in range(n):
            if i % k == 0:
                pre[i] = nums[i]
            else:
                pre[i] = max(pre[i - 1], nums[i])
        for i in range(n - 1, -1, -1):
            if i == n - 1 or (i + 1) % k == 0:
                suf[i] = nums[i]
            else:
                suf[i] = max(suf[i + 1], nums[i])
        return [max(suf[i], pre[i + k - 1]) for i in range(n - k + 1)]
