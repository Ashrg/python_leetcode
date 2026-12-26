"""
729. 我的日程安排表 I
中等
实现一个 MyCalendar 类来存放你的日程安排。如果要添加的日程安排不会造成 重复预订 ，则可以存储这个新的日程安排。

当两个日程安排有一些时间上的交叉时（例如两个日程安排都在同一时间内），就会产生 重复预订 。

日程可以用一对整数 startTime 和 endTime 表示，这里的时间是半开区间，即 [startTime, endTime), 实数 x 的范围为， startTime <= x < endTime 。

实现 MyCalendar 类：
- MyCalendar() 初始化日历对象。
- boolean book(int startTime, int endTime) 如果可以将日程安排成功添加到日历中而不会导致重复预订，返回 true 。否则，返回 false 并且不要将该日程安排添加到日历中。

示例：
输入：
["MyCalendar", "book", "book", "book"]
[[], [10, 20], [15, 25], [20, 30]]
输出：
[null, true, false, true]

提示：
0 <= start < end <= 10^9
每个测试用例，调用 book 方法的次数最多不超过 1000 次。
"""

import bisect


# 解法一：有序区间列表 + 二分检查相邻区间（面试最简短；查 O(log n)，插 O(n)，换 SortedList 可降为 O(log n)）
class MyCalendar:
    def __init__(self):
        self.intervals = []

    def book(self, startTime: int, endTime: int) -> bool:
        idx = bisect.bisect_left(self.intervals, (startTime, endTime))
        if idx > 0 and self.intervals[idx - 1][1] > startTime:
            return False
        if idx < len(self.intervals) and self.intervals[idx][0] < endTime:
            return False
        self.intervals.insert(idx, (startTime, endTime))
        return True


# 解法二：动态开点线段树（值域 [0, 10^9) 按需建节点，查/改均严格 O(log U)）
class _Node:
    __slots__ = ("left", "right", "booked", "lazy")

    def __init__(self):
        self.left = None
        self.right = None
        self.booked = False  # 区间内是否存在任意已预订时间点
        self.lazy = False    # 整个区间是否已完全被预订


class MyCalendarSegmentTree:
    MAX_R = 10**9 - 1

    def __init__(self):
        self.root = _Node()

    def _has_overlap(self, node, l: int, r: int, ql: int, qr: int) -> bool:
        if node is None or not node.booked:
            return False
        if node.lazy or (ql <= l and r <= qr):
            return True
        mid = (l + r) // 2
        if ql <= mid and self._has_overlap(node.left, l, mid, ql, qr):
            return True
        if qr > mid and self._has_overlap(node.right, mid + 1, r, ql, qr):
            return True
        return False

    def _mark(self, node: _Node, l: int, r: int, ql: int, qr: int) -> None:
        node.booked = True
        if ql <= l and r <= qr:
            node.lazy = True
            return
        mid = (l + r) // 2
        if ql <= mid:
            if node.left is None:
                node.left = _Node()
            self._mark(node.left, l, mid, ql, qr)
        if qr > mid:
            if node.right is None:
                node.right = _Node()
            self._mark(node.right, mid + 1, r, ql, qr)

    def book(self, startTime: int, endTime: int) -> bool:
        if self._has_overlap(self.root, 0, self.MAX_R, startTime, endTime - 1):
            return False
        self._mark(self.root, 0, self.MAX_R, startTime, endTime - 1)
        return True
