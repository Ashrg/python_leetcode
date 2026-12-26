"""
307. 区域和检索 - 数组可修改
中等
给你一个数组 nums ，请你完成两类查询。
1. 其中一类查询要求 更新 数组 nums 下标对应的值
2. 另一类查询要求返回数组 nums 中索引 left 和索引 right 之间（ 包含 ）的nums元素的 和 ，其中 left <= right

实现 NumArray 类：
- NumArray(int[] nums) 用整数数组 nums 初始化对象
- void update(int index, int val) 将 nums[index] 的值 更新 为 val
- int sumRange(int left, int right) 返回数组 nums 中索引 left 和索引 right 之间（ 包含 ）的nums元素的 和 （即，nums[left] + nums[left + 1], ..., nums[right]）

示例 1：
输入：
["NumArray", "sumRange", "update", "sumRange"]
[[[1, 3, 5]], [0, 2], [1, 2], [0, 2]]
输出：
[null, 9, null, 8]

提示：
1 <= nums.length <= 3 * 10^4
-100 <= nums[i] <= 100
0 <= index < nums.length
-100 <= val <= 100
0 <= left <= right < nums.length
调用 update 和 sumRange 方法次数不大于 3 * 10^4
"""

import math
from typing import List


# 解法一：树状数组（BIT / Fenwick Tree，O(n) 线性建树，单点改/区间查均 O(log n)，常数最小）
class NumArray:
    def __init__(self, nums: List[int]):
        n = len(nums)
        self.n = n
        self.nums = nums[:]
        self.tree = [0] * (n + 1)
        # O(n) 线性建树：每个节点累加给其直接父节点 i + lowbit(i)
        for i, x in enumerate(nums, 1):
            self.tree[i] += x
            nxt = i + (i & -i)
            if nxt <= n:
                self.tree[nxt] += self.tree[i]

    def update(self, index: int, val: int) -> None:
        delta = val - self.nums[index]
        self.nums[index] = val
        i = index + 1
        while i <= self.n:
            self.tree[i] += delta
            i += i & -i

    def _prefix(self, i: int) -> int:
        s = 0
        while i > 0:
            s += self.tree[i]
            i &= i - 1
        return s

    def sumRange(self, left: int, right: int) -> int:
        return self._prefix(right + 1) - self._prefix(left)


# 解法二：迭代线段树（zkw 自底向上，无递归开销，易改为区间 max/min，改/查均 O(log n)）
class NumArraySegmentTree:
    def __init__(self, nums: List[int]):
        n = len(nums)
        self.n = n
        self.tree = [0] * (2 * n)
        self.tree[n:] = nums
        for i in range(n - 1, 0, -1):
            self.tree[i] = self.tree[i << 1] + self.tree[i << 1 | 1]

    def update(self, index: int, val: int) -> None:
        i = index + self.n
        self.tree[i] = val
        while i > 1:
            i >>= 1
            self.tree[i] = self.tree[i << 1] + self.tree[i << 1 | 1]

    def sumRange(self, left: int, right: int) -> int:
        l, r = left + self.n, right + self.n
        res = 0
        while l <= r:
            if l & 1:
                res += self.tree[l]
                l += 1
            if not (r & 1):
                res += self.tree[r]
                r -= 1
            l >>= 1
            r >>= 1
        return res


# 解法三：分块（Sqrt Decomposition，单点改 O(1)，区间查 O(sqrt(n))，适合写极多读极少场景）
class NumArraySqrt:
    def __init__(self, nums: List[int]):
        self.nums = nums[:]
        self.b = max(1, math.isqrt(len(nums)))
        self.blocks = [0] * ((len(nums) + self.b - 1) // self.b)
        for i, x in enumerate(nums):
            self.blocks[i // self.b] += x

    def update(self, index: int, val: int) -> None:
        self.blocks[index // self.b] += val - self.nums[index]
        self.nums[index] = val

    def sumRange(self, left: int, right: int) -> int:
        b = self.b
        bl, br = left // b, right // b
        if bl == br:
            return sum(self.nums[left : right + 1])
        ans = sum(self.nums[left : (bl + 1) * b])
        ans += sum(self.blocks[bl + 1 : br])
        ans += sum(self.nums[br * b : right + 1])
        return ans
