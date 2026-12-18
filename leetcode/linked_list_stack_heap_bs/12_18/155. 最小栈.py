""" 
155. 最小栈
已解答
中等
相关标签
premium lock icon
相关企业
提示
设计一个支持 push ，pop ，top 操作，并能在常数时间内检索到最小元素的栈。

实现 MinStack 类:

MinStack() 初始化堆栈对象。
void push(int value) 将元素 value 推入堆栈。
void pop() 删除堆栈顶部的元素。
int top() 获取堆栈顶部的元素。
int getMin() 获取堆栈中的最小元素。
 
"""
#同时记录最小和新值
class MinStack:

    def __init__(self):
        self.st = [(0, float('inf'))]


    def push(self, value: int) -> None:
        self.st.append((value, min(value, self.st[-1][1])))

    def pop(self) -> None:
        self.st.pop()

    def top(self) -> int:
        return self.st[-1][0]

    def getMin(self) -> int:
        return self.st[-1][1]


# Your MinStack object will be instantiated and called as such:
# obj = MinStack()
# obj.push(value)
# obj.pop()
# param_3 = obj.top()
# param_4 = obj.getMin()

#字节一面要求 155. 最小栈 使用 O(1) 额外空间，标准考法就是差值法。栈里不存原始值 val，
#而是存差值 diff = val - min_val，再额外维护一个变量 min_val 记录当前栈的最小值。这样除了存数据的主栈本身，不依赖第二个辅助栈，也不需要存二元组。

class MinStack:
    def __init__(self):
        self.st = []       # 存 diff = val - old_min
        self.min_val = 0   # 维护当前栈内最小值

    def push(self, val: int) -> None:
        if not self.st:
            self.st.append(0)
            self.min_val = val
        else:
            diff = val - self.min_val
            self.st.append(diff)
            if diff < 0:   # val 比旧最小值更小，更新最小值
                self.min_val = val

    def pop(self) -> None:
        diff = self.st.pop()
        if diff < 0:       # 说明弹出的是曾经刷新过最小值的元素，还原 old_min
            self.min_val = self.min_val - diff

    def top(self) -> int:
        diff = self.st[-1]
        if diff < 0:       # 刷新了最小值，真实栈顶就是当前的 min_val
            return self.min_val
        return self.min_val + diff

    def getMin(self) -> int:
        return self.min_val
    
