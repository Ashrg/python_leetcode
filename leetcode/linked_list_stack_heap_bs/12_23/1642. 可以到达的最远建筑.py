"""
1642. 可以到达的最远建筑
中等
给你一个整数数组 heights ，表示建筑物的高度。另有一些砖块 bricks 和梯子 ladders 。

你从建筑物 0 开始旅程，不断向后面的建筑物移动，期间可能会用到砖块或梯子。

当从建筑物 i 移动到建筑物 i+1（下标 从 0 开始 ）时：
- 如果当前建筑物的高度 大于或等于 下一建筑物的高度，则不需要梯子或砖块
- 如果当前建筑的高度 小于 下一个建筑的高度，您可以使用 一架梯子 或 (h[i+1] - h[i]) 个砖块

如果以最佳方式使用给定的梯子和砖块，返回你可以到达的最远建筑物的下标（下标 从 0 开始 ）。

示例 1：
输入：heights = [4,2,7,6,9,14,12], bricks = 5, ladders = 1
输出：4
解释：从建筑物 0 出发，你可以按此方案完成旅程：
- 不使用砖块或梯子到达建筑物 1 ，因为 4 >= 2
- 使用 5 个砖块到达建筑物 2 。你必须使用砖块或梯子，因为 2 < 7
- 不使用砖块或梯子到达建筑物 3 ，因为 7 >= 6
- 使用唯一的梯子到达建筑物 4 。你必须使用砖块或梯子，因为 6 < 9
无法越过建筑物 4 ，因为没有更多砖块或梯子。

示例 2：
输入：heights = [4,12,2,7,3,18,20,3,19], bricks = 10, ladders = 2
输出：7

示例 3：
输入：heights = [14,3,19,3], bricks = 17, ladders = 0
输出：3

提示：
1 <= heights.length <= 10^5
1 <= heights[i] <= 10^6
0 <= bricks <= 10^9
0 <= ladders <= heights.length
"""

import heapq
from typing import List


# 解法一：最小堆反悔（优先用梯子，超出数量时把最小高度差改用砖块，时间 O(n log L)，空间 O(L)）
class Solution:
    def furthestBuilding(self, heights: List[int], bricks: int, ladders: int) -> int:
        min_h = []  # 记录当前用梯子跨越的高度差
        for i in range(len(heights) - 1):
            diff = heights[i + 1] - heights[i]
            if diff <= 0:
                continue
            heapq.heappush(min_h, diff)
            if len(min_h) > ladders:
                bricks -= heapq.heappop(min_h)
                if bricks < 0:
                    return i
        return len(heights) - 1


# 解法二：最大堆反悔（优先用砖块，砖块耗尽时把历史最大爬升反悔换成梯子，时间 O(n log n)，空间 O(n)）
class SolutionMaxHeap:
    def furthestBuilding(self, heights: List[int], bricks: int, ladders: int) -> int:
        max_h = []  # 记录用砖块跨越的高度差（存相反数）
        for i in range(len(heights) - 1):
            diff = heights[i + 1] - heights[i]
            if diff <= 0:
                continue
            bricks -= diff
            heapq.heappush(max_h, -diff)
            if bricks < 0:
                if ladders == 0:
                    return i
                ladders -= 1
                bricks += -heapq.heappop(max_h)
        return len(heights) - 1


# 解法三：二分答案 + 贪心校验（离线视角，最大 ladders 次爬升全给梯子，时间 O(n log^2 n)）
class SolutionBinarySearch:
    def furthestBuilding(self, heights: List[int], bricks: int, ladders: int) -> int:
        def can_reach(end: int) -> bool:
            diffs = [
                heights[i + 1] - heights[i]
                for i in range(end)
                if heights[i + 1] > heights[i]
            ]
            if len(diffs) <= ladders:
                return True
            diffs.sort()
            return sum(diffs[: len(diffs) - ladders]) <= bricks

        lo, hi = 0, len(heights) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if can_reach(mid):
                lo = mid
            else:
                hi = mid - 1
        return lo
