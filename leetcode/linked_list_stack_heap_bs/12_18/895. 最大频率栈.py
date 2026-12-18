""" 
895. 最大频率栈
已解答
困难
相关标签
premium lock icon
相关企业
设计一个类似堆栈的数据结构，将元素推入堆栈，并从堆栈中弹出出现频率最高的元素。

实现 FreqStack 类:

FreqStack() 构造一个空的堆栈。
void push(int val) 将一个整数 val 压入栈顶。
int pop() 删除并返回堆栈中出现频率最高的元素。
如果出现频率最高的元素不只一个，则移除并返回最接近栈顶的元素。
 
"""
from collections import defaultdict


#分桶栈 构造长度为max_freq的桶
class FreqStack:
    def __init__(self):
        self.stacks = []  # 栈套栈，stacks 中的每个元素都是一个栈
        self.cnt = defaultdict(int)  # 每个 val 的出现次数

    def push(self, val: int) -> None:
        if self.cnt[val] == len(self.stacks):  # 这个元素的频率已经是目前最多的，现在又出现了一次
            self.stacks.append([val])  # 那么必须创建一个新栈
        else:
            self.stacks[self.cnt[val]].append(val)  # 否则就压入对应的栈
        self.cnt[val] += 1  # 更新频率

    def pop(self) -> int:
        val = self.stacks[-1].pop()  # 弹出最右侧栈的栈顶元素
        if not self.stacks[-1]:  # 弹出后，最右侧栈为空
            self.stacks.pop()  # 删除
        self.cnt[val] -= 1  # 更新频率
        return val
    

class FreqStack:
    def __init__(self):
        self.cnt = defaultdict(int)
        self.stacks = []  # stacks[i] 存频率为 i + 1 的元素，len(stacks) 即 max_freq

    def push(self, val: int) -> None:
        self.cnt[val] += 1
        f = self.cnt[val]
        if f > len(self.stacks):
            self.stacks.append([])
        self.stacks[f - 1].append(val)

    def pop(self) -> int:
        val = self.stacks[-1].pop()
        self.cnt[val] -= 1
        if not self.stacks[-1]:
            self.stacks.pop()
        return val
    

#优先队列/最大堆解法
from heapq import heappush, heappop
class FreqStack:
    def __init__(self):
        #哈希记录 某个元素出现频率
        self.c=defaultdict(int)
        #栈游标 数字越大 越靠近栈顶
        self.cur=0
        #优先队列
        self.q=[]
    def push(self, val: int) -> None:
        #当push一个数进来的时候 
        #将这个数的出现（频率,这个数的游标,以及这个数的值）放入优先队列 
        #py注意采用负值 小变大
        self.c[val]+=1
        heappush(self.q,(-self.c[val],-self.cur,val))
        self.cur+=1
    def pop(self) -> int:
        #直接从优先队列获取 出现频率最大 游标最大的数
        _,_,v =heappop(self.q)
        #注意只是弹出了一个元素 这个数的 频率并没有变为0 只是降低1个
        self.c[v]-=1
        return v 