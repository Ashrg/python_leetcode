""" 
2080. 区间内查询数字的频率

请你设计一个数据结构，它能求出给定子数组内一个给定值的 频率 。

子数组中一个值的 频率 指的是这个子数组中这个值的出现次数。

请你实现 RangeFreqQuery 类：

RangeFreqQuery(int[] arr) 用下标从 0 开始的整数数组 arr 构造一个类的实例。
int query(int left, int right, int value) 返回子数组 arr[left...right] 中 value 的 频率 。
一个 子数组 指的是数组中一段连续的元素。arr[left...right] 指的是 nums 中包含下标 left 和 right 在内 的中间一段连续元素。

 

示例 1：

输入：
["RangeFreqQuery", "query", "query"]
[[[12, 33, 4, 56, 22, 2, 34, 33, 22, 12, 34, 56]], [1, 2, 4], [0, 11, 33]]
输出：
[null, 1, 2]

解释：
RangeFreqQuery rangeFreqQuery = new RangeFreqQuery([12, 33, 4, 56, 22, 2, 34, 33, 22, 12, 34, 56]);
rangeFreqQuery.query(1, 2, 4); // 返回 1 。4 在子数组 [33, 4] 中出现 1 次。
rangeFreqQuery.query(0, 11, 33); // 返回 2 。33 在整个子数组中出现 2 次。
 

提示：

1 <= arr.length <= 105
1 <= arr[i], value <= 104
0 <= left <= right < arr.length
调用 query 不超过 105 次。
"""

def lower_bound(nums: list[int], target: int):
            left, right = 0 , len(nums) - 1
            while left <= right:
                #left + (right - left) //2 防溢出的写法
                mid = (left + right) // 2
                if nums[mid] < target:
                    left = mid + 1
                else:
                    right = mid - 1
            return left
from collections import defaultdict
from bisect import bisect_left, bisect_right
#内置的二分查找函数！！
class RangeFreqQuery:

    def __init__(self, arr: list[int]):
        #构建记录数值的哈希列表 查询过程将对数值的查询转为对下标的查询！！！ 数据结构的重要性
        self.pos = defaultdict(list)
        for idx, val in enumerate(arr):
            self.pos[val].append(idx)  # 下标按顺序追加，天然升序

    def query(self, left: int, right: int, value: int) -> int:
        """ 持续用list的复制 超时 改变数据结构来处理此问题
        sub_arr = self.arr[left: right + 1]
        sub_arr.sort()
        first = lower_bound(sub_arr, value)
        if first > (right - left) or sub_arr[first] != value:
            return 0
        last = lower_bound(sub_arr, value + 1)
        return last - first
        """
        indices = self.pos[value]

        return lower_bound(indices,right + 1) - lower_bound(indices, left)
# Your RangeFreqQuery object will be instantiated and called as such:
# obj = RangeFreqQuery(arr)
# param_1 = obj.query(left,right,value)