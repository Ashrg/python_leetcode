""" 
1381. 设计一个支持增量操作的栈
已解答
中等
相关标签
premium lock icon
相关企业
提示
请你设计一个支持对其元素进行增量操作的栈。

实现自定义栈类 CustomStack ：

CustomStack(int maxSize)：用 maxSize 初始化对象，maxSize 是栈中最多能容纳的元素数量。
void push(int x)：如果栈还未增长到 maxSize ，就将 x 添加到栈顶。
int pop()：弹出栈顶元素，并返回栈顶的值，或栈为空时返回 -1 。
void inc(int k, int val)：栈底的 k 个元素的值都增加 val 。如果栈中元素总数小于 k ，则栈中的所有元素都增加 val 。
"""

class CustomStack:
    def __init__(self, maxSize: int):
        self.st = []
        self.max_size = maxSize

    def push(self, x: int) -> None:
        if len(self.st) < self.max_size:
            self.st.append(x)

    def pop(self) -> int:
        return self.st.pop() if self.st else -1

    def increment(self, k: int, val: int) -> None:
        for i in range(min(k, len(self.st))):
            self.st[i] += val

#二元组懒标记
    def __init__(self, maxSize: int):
        self.st = []  # 存 [原始值, 给 0..i 的累积增量]
        self.max_size = maxSize

    def push(self, x: int) -> None:
        if len(self.st) < self.max_size:
            self.st.append([x, 0])

    def pop(self) -> int:
        if not self.st:
            return -1
        val, inc = self.st.pop()
        if self.st:
            self.st[-1][1] += inc  # 直接传给新的栈顶，不用算下标 i - 1
        return val + inc

    def increment(self, k: int, val: int) -> None:
        if self.st:
            idx = min(k, len(self.st)) - 1
            self.st[idx][1] += val