"""
295. 数据流的中位数
困难
中位数是有序整数列表中的中间值。如果列表的大小是偶数，则没有中间值，中位数是两个中间值的平均值。

例如 arr = [2,3,4] 的中位数是 3 。
例如 arr = [2,3] 的中位数是 (2 + 3) / 2 = 2.5 。
实现 MedianFinder 类:

MedianFinder() 初始化 MedianFinder 对象。
void addNum(int num) 将数据流中的整数 num 添加到数据结构中。
double findMedian() 返回到目前为止所有元素的中位数。与实际答案相差 10^-5 以内的答案将被接受。

示例 1：
输入
["MedianFinder", "addNum", "addNum", "findMedian", "addNum", "findMedian"]
[[], [1], [2], [], [3], []]
输出
[null, null, null, 1.5, null, 2.0]

解释
MedianFinder medianFinder = new MedianFinder();
medianFinder.addNum(1);    // arr = [1]
medianFinder.addNum(2);    // arr = [1, 2]
medianFinder.findMedian(); // 返回 1.5 ((1 + 2) / 2)
medianFinder.addNum(3);    // arr[1, 2, 3]
medianFinder.findMedian(); // return 2.0

提示:
-10^5 <= num <= 10^5
在调用 findMedian 之前，数据结构中至少有一个元素
最多 5 * 10^4 次调用 addNum 和 findMedian

进阶:
如果数据流中所有整数都在 0 到 100 范围内，你将如何优化你的算法？
如果数据流中 99% 的整数都在 0 到 100 范围内，你将如何优化你的算法？
"""

import bisect
import heapq


# 解法一：对顶堆（左最大堆 + 右最小堆，addNum O(log n)，findMedian O(1)，空间 O(n)）
class MedianFinder:
    def __init__(self):
        # 约定：len(left) == len(right) 或 len(left) == len(right) + 1
        self.left = []   # 最大堆（存相反数），维护较小的一半
        self.right = []  # 最小堆，维护较大的一半

    def addNum(self, num: int) -> None:
        if len(self.left) == len(self.right):
            # 先过一遍右堆，把最小值挤入左堆，确保左堆全体 <= 右堆全体
            heapq.heappush(self.left, -heapq.heappushpop(self.right, num))
        else:
            # 先过一遍左堆，把最大值挤入右堆
            heapq.heappush(self.right, -heapq.heappushpop(self.left, -num))

    def findMedian(self) -> float:
        if len(self.left) > len(self.right):
            return float(-self.left[0])
        return (-self.left[0] + self.right[0]) / 2.0


# 解法二：有序列表 + 二分插入（基线方案，addNum O(n)，findMedian O(1)，便于对比复杂度）
class MedianFinderBisect:
    def __init__(self):
        self.arr = []

    def addNum(self, num: int) -> None:
        bisect.insort(self.arr, num)

    def findMedian(self) -> float:
        n = len(self.arr)
        mid = n // 2
        if n % 2 == 1:
            return float(self.arr[mid])
        return (self.arr[mid - 1] + self.arr[mid]) / 2.0
