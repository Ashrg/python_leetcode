"""
2034. 股票价格波动
中等
给你一支股票价格的数据流。数据流中每一条记录包含一个 时间戳 和该时间点股票对应的 价格 。

不巧的是，由于股票市场内在的波动性，股票价格记录可能不是按时间顺序到来的。某些情况下，有的记录可能是错的。如果两个有相同时间戳的记录出现在数据流中，前一条记录视为错误记录，后出现的记录 更正 前一条错误的记录。

请你设计一个算法，实现：
- 更新 股票在某一时间戳的股票价格，如果有之前同一时间戳的价格，这一操作将 更正 之前的错误价格。
- 找到当前记录里 最新股票价格 。最新股票价格 定义为时间戳最晚的股票价格。
- 找到当前记录里股票的 最高价格 。
- 找到当前记录里股票的 最低价格 。

请你实现 StockPrice 类：
- StockPrice() 初始化对象，当前无股票价格记录。
- void update(int timestamp, int price) 在时间点 timestamp 更新股票价格为 price 。
- int current() 返回股票 最新价格 。
- int maximum() 返回股票 最高价格 。
- int minimum() 返回股票 最低价格 。

示例 1：
输入：
["StockPrice", "update", "update", "current", "maximum", "update", "maximum", "update", "minimum"]
[[], [1, 10], [2, 5], [], [], [1, 3], [], [4, 2], []]
输出：
[null, null, null, 5, 10, null, 5, null, 2]

提示：
1 <= timestamp, price <= 10^9
update，current，maximum 和 minimum 总 调用次数不超过 10^5 。
current，maximum 和 minimum 被调用时，update 操作 至少 已经被调用过 一次 。
"""

from collections import defaultdict
import heapq


# 解法一：哈希表 + 双堆状态校验懒删除（update O(log n)，max/min 均摊 O(log n)，最简洁）
class StockPrice:
    def __init__(self):
        self.time_price = {}
        self.max_time = 0
        self.max_h = []  # (-price, timestamp)
        self.min_h = []  # (price, timestamp)

    def update(self, timestamp: int, price: int) -> None:
        self.time_price[timestamp] = price
        if timestamp > self.max_time:
            self.max_time = timestamp
        heapq.heappush(self.max_h, (-price, timestamp))
        heapq.heappush(self.min_h, (price, timestamp))

    def current(self) -> int:
        return self.time_price[self.max_time]

    def maximum(self) -> int:
        # 堆顶记录的价格与当前真实价格不符，说明已过期，弹出
        while -self.max_h[0][0] != self.time_price[self.max_h[0][1]]:
            heapq.heappop(self.max_h)
        return -self.max_h[0][0]

    def minimum(self) -> int:
        while self.min_h[0][0] != self.time_price[self.min_h[0][1]]:
            heapq.heappop(self.min_h)
        return self.min_h[0][0]


# 解法二：通用频次账本式懒删除（不依赖唯一 key 校验，可泛化到任意元素删除场景）
class StockPriceLazyCount:
    def __init__(self):
        self.time_price = {}
        self.max_time = 0
        self.max_h = []
        self.min_h = []
        self.max_del = defaultdict(int)
        self.min_del = defaultdict(int)

    def update(self, timestamp: int, price: int) -> None:
        if timestamp in self.time_price:
            old = self.time_price[timestamp]
            if old == price:
                return
            self.max_del[old] += 1
            self.min_del[old] += 1
        self.time_price[timestamp] = price
        if timestamp > self.max_time:
            self.max_time = timestamp
        heapq.heappush(self.max_h, -price)
        heapq.heappush(self.min_h, price)

    def current(self) -> int:
        return self.time_price[self.max_time]

    def maximum(self) -> int:
        while self.max_del[-self.max_h[0]] > 0:
            self.max_del[-heapq.heappop(self.max_h)] -= 1
        return -self.max_h[0]

    def minimum(self) -> int:
        while self.min_del[self.min_h[0]] > 0:
            self.min_del[heapq.heappop(self.min_h)] -= 1
        return self.min_h[0]
