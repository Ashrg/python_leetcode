""" 
面试题 16.10. 生存人数
中等
相关标签
premium lock icon
相关企业
提示
给定 N 个人的出生年份和死亡年份，第 i 个人的出生年份为 birth[i]，死亡年份为 death[i]，实现一个方法以计算生存人数最多的年份。

你可以假设所有人都出生于 1900 年至 2000 年（含 1900 和 2000 ）之间。如果一个人在某一年的任意时期处于生存状态，那么他应该被纳入那一年的统计中。例如，生于 1908 年、死于 1909 年的人应当被列入 1908 年和 1909 年的计数。

如果有多个年份生存人数相同且均为最大值，输出其中最小的年份。

 

示例：

输入：
birth = [1900, 1901, 1950]
death = [1948, 1951, 2000]
输出： 1901
 

提示：

0 < birth.length == death.length <= 10000
birth[i] <= death[i]
"""
from itertools import accumulate
#与模板2848 一样的解法
class Solution:
    def maxAliveYear(self, birth: list[int], death: list[int]) -> int:
        max_year = max(year for year in death)
        diff = [0]*(max_year + 2)
        n = len(birth)
        for i in range(n):
            diff[birth[i]] += 1
            diff[death[i] + 1] -= 1
        
        ans = 0
        idx = 0
        for i, s in enumerate(accumulate(diff)):
            if s > ans:
                ans = s
                idx = i 
        
        return idx
#省空间 用偏移量的写法 注意实际题目数据范围
class Solution:
    def maxAliveYear(self, birth: list[int], death: list[int]) -> int:
        offset = 1900
        # 1900~2000 共 101 个年份，加上 death + 1 需要多 1 位，共 102 个位置（下标 0~101）
        diff = [0] * 102
        
        for b, d in zip(birth, death):
            diff[b - offset] += 1
            diff[d - offset + 1] -= 1
            
        ans = 0
        idx = 0
        for i, s in enumerate(accumulate(diff)):
            if s > ans:
                ans = s
                idx = i
        return idx + offset
                
