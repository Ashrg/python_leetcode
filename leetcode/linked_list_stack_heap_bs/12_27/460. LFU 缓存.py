"""
460. LFU 缓存
困难
请你为 最不经常使用（LFU）缓存算法设计并实现数据结构。

实现 LFUCache 类：
- LFUCache(int capacity) - 用数据结构的容量 capacity 初始化对象
- int get(int key) - 如果键 key 存在于缓存中，则获取键的值，否则返回 -1 。
- void put(int key, int value) - 如果键 key 已存在，则变更其值；如果键不存在，请插入键值对。当缓存达到其容量 capacity 时，则应该在插入新项之前，移除最不经常使用的项。在此问题中，当存在平局（即两个或更多个键具有相同使用频率）时，应该去除 最久未使用 的键。

为了确定最不常使用的键，可以为缓存中的每个键维护一个 使用计数器 。使用计数最小的键是最久未使用的键。

当一个键首次插入到缓存中时，它的使用计数器被设置为 1 (由于 put 操作)。对缓存中的键执行 get 或 put 操作，使用计数器的值将会递增。

函数 get 和 put 必须以 O(1) 的平均时间复杂度运行。

示例：
输入：
["LFUCache", "put", "put", "get", "put", "get", "get", "put", "get", "get", "get"]
[[2], [1, 1], [2, 2], [1], [3, 3], [2], [3], [4, 4], [1], [3], [4]]
输出：
[null, null, null, 1, null, -1, 3, null, -1, 3, 4]

提示：
1 <= capacity <= 10^4
0 <= key <= 10^5
0 <= value <= 10^9
最多调用 2 * 10^5 次 get 和 put 方法
"""

from collections import OrderedDict, defaultdict


# 解法一：双哈希表 + 频次分桶循环双向链表（经典 Hard 手撕模板，get/put 严格 O(1)）
class _LFUNode:
    __slots__ = ("key", "val", "freq", "prev", "next")

    def __init__(self, key: int = 0, val: int = 0):
        self.key = key
        self.val = val
        self.freq = 1
        self.prev = None
        self.next = None


def _new_dummy() -> _LFUNode:
    d = _LFUNode()
    d.prev = d
    d.next = d
    return d


class LFUCache:
    def __init__(self, capacity: int):
        self.cap = capacity
        self.min_freq = 0
        self.key_to_node = {}
        self.freq_to_dummy = defaultdict(_new_dummy)

    def _remove(self, node: _LFUNode) -> None:
        node.prev.next = node.next
        node.next.prev = node.prev

    def _push_front(self, freq: int, node: _LFUNode) -> None:
        dummy = self.freq_to_dummy[freq]
        node.prev = dummy
        node.next = dummy.next
        dummy.next.prev = node
        dummy.next = node

    def _touch(self, node: _LFUNode) -> None:
        f = node.freq
        self._remove(node)
        dummy = self.freq_to_dummy[f]
        if dummy.next is dummy:
            del self.freq_to_dummy[f]
            if self.min_freq == f:
                self.min_freq += 1
        node.freq = f + 1
        self._push_front(node.freq, node)

    def get(self, key: int) -> int:
        node = self.key_to_node.get(key)
        if node is None:
            return -1
        self._touch(node)
        return node.val

    def put(self, key: int, value: int) -> None:
        if self.cap == 0:
            return
        node = self.key_to_node.get(key)
        if node is not None:
            node.val = value
            self._touch(node)
            return
        if len(self.key_to_node) == self.cap:
            dummy = self.freq_to_dummy[self.min_freq]
            evict = dummy.prev
            self._remove(evict)
            if dummy.next is dummy:
                del self.freq_to_dummy[self.min_freq]
            del self.key_to_node[evict.key]
        node = _LFUNode(key, value)
        self.key_to_node[key] = node
        self._push_front(1, node)
        self.min_freq = 1


# 解法二：双哈希表 + OrderedDict 频次桶（Python 工程简洁版，同样严格 O(1)）
class LFUCacheOrderedDict:
    def __init__(self, capacity: int):
        self.cap = capacity
        self.min_freq = 0
        self.key_to_fv = {}  # key -> [freq, val]
        self.freq_to_od = defaultdict(OrderedDict)

    def _touch(self, key: int) -> int:
        freq, val = self.key_to_fv[key]
        od = self.freq_to_od[freq]
        del od[key]
        if not od:
            del self.freq_to_od[freq]
            if self.min_freq == freq:
                self.min_freq += 1
        self.key_to_fv[key][0] = freq + 1
        self.freq_to_od[freq + 1][key] = None
        return val

    def get(self, key: int) -> int:
        if key not in self.key_to_fv:
            return -1
        return self._touch(key)

    def put(self, key: int, value: int) -> None:
        if self.cap == 0:
            return
        if key in self.key_to_fv:
            self.key_to_fv[key][1] = value
            self._touch(key)
            return
        if len(self.key_to_fv) == self.cap:
            od = self.freq_to_od[self.min_freq]
            evict_key, _ = od.popitem(last=False)
            if not od:
                del self.freq_to_od[self.min_freq]
            del self.key_to_fv[evict_key]
        self.key_to_fv[key] = [1, value]
        self.freq_to_od[1][key] = None
        self.min_freq = 1
