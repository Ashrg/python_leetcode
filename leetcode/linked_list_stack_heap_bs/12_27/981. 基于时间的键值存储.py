"""
981. 基于时间的键值存储
中等
设计一个基于时间的键值数据结构，该结构可以在不同时间戳存储对应同一个键的多个值，并针对特定时间戳检索键对应的值。

实现 TimeMap 类：
- TimeMap() 初始化数据结构对象
- void set(String key, String value, int timestamp) 存储给定时间戳 timestamp 时的键 key 和值 value。
- String get(String key, int timestamp) 返回一个值，该值在之前调用了 set，其中 timestamp_prev <= timestamp 。如果有多个这样的值，它将返回与最大 timestamp_prev 关联的值。如果没有值，则返回空字符串（""）。

示例 1：
输入：
["TimeMap", "set", "get", "get", "set", "get", "get"]
[[], ["foo", "bar", 1], ["foo", 1], ["foo", 3], ["foo", "bar2", 4], ["foo", 4], ["foo", 5]]
输出：
[null, null, "bar", "bar", null, "bar2", "bar2"]

提示：
1 <= key.length, value.length <= 100
key 和 value 由小写英文字母和数字组成
1 <= timestamp <= 10^7
set 操作中的时间戳 timestamp 都是严格递增的
最多调用 set 和 get 操作 2 * 10^5 次
"""

import bisect
from collections import defaultdict


# 解法一：哈希表 + 并行有序数组 + bisect_right（利用时间戳严格递增，set O(1)，get O(log k)）
class TimeMap:
    def __init__(self):
        self.times = defaultdict(list)
        self.vals = defaultdict(list)

    def set(self, key: str, value: str, timestamp: int) -> None:
        self.times[key].append(timestamp)
        self.vals[key].append(value)

    def get(self, key: str, timestamp: int) -> str:
        ts = self.times.get(key)
        if not ts:
            return ""
        # 找最后一个 <= timestamp 的位置
        idx = bisect.bisect_right(ts, timestamp) - 1
        return self.vals[key][idx] if idx >= 0 else ""


# 解法二：支持乱序时间戳与同时间戳覆写的通用版（应对面试追问，有序插入 / 可无缝替换为 SortedList）
class TimeMapOutOfOrder:
    def __init__(self):
        self.times = defaultdict(list)
        self.vals = defaultdict(list)

    def set(self, key: str, value: str, timestamp: int) -> None:
        ts = self.times[key]
        vs = self.vals[key]
        # 常见递增情况 O(1) 快路径，乱序时二分定位插入或覆写
        if not ts or timestamp > ts[-1]:
            ts.append(timestamp)
            vs.append(value)
            return
        idx = bisect.bisect_left(ts, timestamp)
        if idx < len(ts) and ts[idx] == timestamp:
            vs[idx] = value
        else:
            ts.insert(idx, timestamp)
            vs.insert(idx, value)

    def get(self, key: str, timestamp: int) -> str:
        ts = self.times.get(key)
        if not ts:
            return ""
        idx = bisect.bisect_right(ts, timestamp) - 1
        return self.vals[key][idx] if idx >= 0 else ""
