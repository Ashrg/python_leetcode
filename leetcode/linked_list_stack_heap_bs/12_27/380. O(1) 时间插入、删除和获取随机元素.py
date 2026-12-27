"""
380. O(1) 时间插入、删除和获取随机元素
中等
实现 RandomizedSet 类：
- RandomizedSet() 初始化 RandomizedSet 对象
- bool insert(int val) 当元素 val 不存在时，向集合中插入该项，并返回 true ；否则，返回 false 。
- bool remove(int val) 当元素 val 存在时，从集合中移除该项，并返回 true ；否则，返回 false 。
- int getRandom() 随机返回现有集合中的一项（测试用例保证调用此方法时集合中至少存在一个元素）。每个元素应该有 相同的概率 被返回。

你必须实现类的所有函数，并满足每个函数的 平均 时间复杂度为 O(1) 。

示例：
输入
["RandomizedSet", "insert", "remove", "insert", "getRandom", "remove", "insert", "getRandom"]
[[], [1], [2], [2], [], [1], [2], []]
输出
[null, true, false, true, 2, true, false, 2]

提示：
-2^31 <= val <= 2^31 - 1
最多调用 insert、remove 和 getRandom 函数 2 * 10^5 次
在调用 getRandom 方法时，数据结构中 至少存在一个 元素。
"""

import random


# 解法一：动态数组 + 哈希表（尾部交换删，全部操作均摊 O(1)，面试最优）
class RandomizedSet:
    def __init__(self):
        self.arr = []
        self.pos = {}

    def insert(self, val: int) -> bool:
        if val in self.pos:
            return False
        self.pos[val] = len(self.arr)
        self.arr.append(val)
        return True

    def remove(self, val: int) -> bool:
        if val not in self.pos:
            return False
        idx = self.pos.pop(val)
        last = self.arr.pop()
        # 若删的不是尾元素，把尾元素搬到空位并同步更新下标
        if idx < len(self.arr):
            self.arr[idx] = last
            self.pos[last] = idx
        return True

    def getRandom(self) -> int:
        return random.choice(self.arr)


# 解法二：墓碑懒删除 + 半满压缩 + 拒绝采样（不移动已有元素下标，均摊/期望仍 O(1)）
class RandomizedSetTombstone:
    def __init__(self):
        self.arr = []
        self.pos = {}

    def insert(self, val: int) -> bool:
        if val in self.pos:
            return False
        self.pos[val] = len(self.arr)
        self.arr.append(val)
        return True

    def remove(self, val: int) -> bool:
        if val not in self.pos:
            return False
        idx = self.pos.pop(val)
        self.arr[idx] = None
        if not self.pos:
            self.arr.clear()
        elif len(self.arr) > 2 * len(self.pos):
            # 有效元素占比低于 50% 时重建压缩，保证拒绝采样期望重试 <= 2 次
            new_arr = []
            for x in self.arr:
                if x is not None:
                    self.pos[x] = len(new_arr)
                    new_arr.append(x)
            self.arr = new_arr
        return True

    def getRandom(self) -> int:
        while True:
            x = random.choice(self.arr)
            if x is not None:
                return x
