""" 
面试题 17.05. 字母与数字
已解答
中等
相关标签
premium lock icon
相关企业
提示
给定一个放有字母和数字的数组，找到最长的子数组，且包含的字母和数字的个数相同。

返回该子数组，若存在多个最长子数组，返回左端点下标值最小的子数组。若不存在这样的数组，返回一个空数组。

示例 1：

输入：["A","1","B","C","D","2","3","4","E","5","F","G","6","7","H","I","J","K","L","M"]

输出：["A","1","B","C","D","2","3","4","E","5","F","G","6","7"]
示例 2：

输入：["A","A"]

输出：[]
提示：

array.length <= 100000
"""
#把找字母数字相同转换为一个只有1和-1的list  [i,j]和为0的最大长度
class Solution:
    def findLongestSubarray(self, array: list[str]) -> list[str]:
        n = len(array)
        to_do = [0]*n

        for i in range(n):
            to_do[i] = 1 if array[i].isalpha() else -1
        
        first_seen = {0:-1}
        max_len = 0
        prefix_sum = 0
        start = 0

        for i,x in enumerate(to_do):

            prefix_sum += x

            if prefix_sum in first_seen:
                curr_len = i - first_seen[prefix_sum]
                if curr_len > max_len:
                    start = first_seen[prefix_sum] + 1
                    max_len = curr_len
            else:
                first_seen[prefix_sum] = i 
        
        return array[start:start + max_len]

#改进 可以不开个数组 只用个prefix_sum来模拟维护 省O(n)空间

class Solution:
    def findLongestSubarray(self, array: list[str]) -> list[str]:
        # 记录每个前缀和「第一次」出现的下标
        first_seen = {0: -1}
        prefix_sum = 0
        max_len = 0
        start = 0  # 记录最长子数组的起始下标

        for i, s in enumerate(array):
            # 字母记为 +1，数字记为 -1
            prefix_sum += 1 if s.isalpha() else -1

            if prefix_sum in first_seen:
                curr_len = i - first_seen[prefix_sum]
                # 严格大于 > 保证长度相同时保留左端点更小的子数组
                if curr_len > max_len:
                    max_len = curr_len
                    start = first_seen[prefix_sum] + 1
            else:
                first_seen[prefix_sum] = i

        # 若不存在合法子数组，max_len 为 0，切片 array[0:0] 恰好返回 []
        return array[start : start + max_len]