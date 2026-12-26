"""
731. 我的日程安排表 II
中等
实现一个程序来存放你的日程安排。如果要添加的时间内不会导致三重预订时，则可以存储这个新的日程安排。

当三个日程安排有一些时间上的交叉时（例如三个日程安排都在同一时间内），就会产生 三重预订。

事件能够用一对整数 startTime 和 endTime 表示，在一个半开区间的时间 [startTime, endTime) 上预定。实数 x 的范围为 startTime <= x < endTime。

实现 MyCalendarTwo 类：
- MyCalendarTwo() 初始化日历对象。
- boolean book(int startTime, int endTime) 如果可以将日程安排成功添加到日历中而不会导致三重预订，返回 true。否则，返回 false 并且不要将该日程安排添加到日历中。

示例 1：
输入：
["MyCalendarTwo", "book", "book", "book", "book", "book", "book"]
[[], [10, 20], [50, 60], [10, 40], [5, 15], [5, 10], [25, 55]]
输出：
[null, true, true, true, false, true, true]

提示：
0 <= start < end <= 10^9
最多调用 book 1000 次。
"""

from collections import defaultdict


# 解法一：动态开点 Lazy 线段树（标记永久化：区间加 + 区间最值，单次 O(log U)，可直接推广到任意 k 重预订）
class _SegNode:
    __slots__ = ("left", "right", "val", "lazy")

    def __init__(self):
        self.left = None
        self.right = None
        self.val = 0   # 当前区间的最大值（已包含 lazy）
        self.lazy = 0  # 施加在整个当前区间的增量


class MyCalendarTwo:
    MAX_R = 10**9 - 1

    def __init__(self):
        self.root = _SegNode()

    def _query_max(self, node, l: int, r: int, ql: int, qr: int) -> int:
        if node is None:
            return 0
        if ql <= l and r <= qr:
            return node.val
        mid = (l + r) // 2
        res = 0
        if ql <= mid:
            res = max(res, self._query_max(node.left, l, mid, ql, qr))
        if qr > mid:
            res = max(res, self._query_max(node.right, mid + 1, r, ql, qr))
        return res + node.lazy

    def _update_add(self, node: _SegNode, l: int, r: int, ql: int, qr: int, delta: int) -> None:
        if ql <= l and r <= qr:
            node.lazy += delta
            node.val += delta
            return
        mid = (l + r) // 2
        if ql <= mid:
            if node.left is None:
                node.left = _SegNode()
            self._update_add(node.left, l, mid, ql, qr, delta)
        if qr > mid:
            if node.right is None:
                node.right = _SegNode()
            self._update_add(node.right, mid + 1, r, ql, qr, delta)
        l_val = node.left.val if node.left else 0
        r_val = node.right.val if node.right else 0
        node.val = node.lazy + max(l_val, r_val)

    def book(self, startTime: int, endTime: int) -> bool:
        if self._query_max(self.root, 0, self.MAX_R, startTime, endTime - 1) >= 2:
            return False
        self._update_add(self.root, 0, self.MAX_R, startTime, endTime - 1, 1)
        return True


# 解法二：双区间列表（booked 存全部预订，overlaps 存二重重叠；面试手写最轻快，单次 O(n)）
class MyCalendarTwoList:
    def __init__(self):
        self.booked = []
        self.overlaps = []

    def book(self, startTime: int, endTime: int) -> bool:
        for s, e in self.overlaps:
            if s < endTime and startTime < e:
                return False
        for s, e in self.booked:
            if s < endTime and startTime < e:
                self.overlaps.append((max(s, startTime), min(e, endTime)))
        self.booked.append((startTime, endTime))
        return True


# 解法三：差分扫描线（试探性 +1/-1，扫描前缀和超 2 则回滚，单次 O(n log n)）
class MyCalendarTwoDiff:
    def __init__(self):
        self.diff = defaultdict(int)

    def book(self, startTime: int, endTime: int) -> bool:
        self.diff[startTime] += 1
        self.diff[endTime] -= 1
        cur = 0
        for t in sorted(self.diff):
            cur += self.diff[t]
            if cur > 2:
                self.diff[startTime] -= 1
                self.diff[endTime] += 1
                return False
        return True
