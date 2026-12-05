""" 
3623. 统计梯形的数目 I

给你一个二维整数数组 points，其中 points[i] = [xi, yi] 表示第 i 个点在笛卡尔平面上的坐标。

水平梯形 是一种凸四边形，具有 至少一对 水平边（即平行于 x 轴的边）。两条直线平行当且仅当它们的斜率相同。

返回可以从 points 中任意选择四个不同点组成的 水平梯形 数量。

由于答案可能非常大，请返回结果对 109 + 7 取余数后的值。

 

示例 1：

输入： points = [[1,0],[2,0],[3,0],[2,2],[3,2]]

输出： 3

解释：
"""
#构建 同y的哈希表 同y值哈希表任意两x组合即可作为一条合理的边 不同y值任意边组合为符合条件的梯形 对于求组合采用遍历右 维护左
from collections import defaultdict
from math import comb

class Solution:
    def countTrapezoids(self, points: list[list[int]]) -> int:
        y_groups = defaultdict(list)
        ans = 0
        total_sub_ans = 0

        for x, y in points:
            y_groups[y].append(x)
        
        for x in y_groups.values():
            n = len(x)
            if n < 2:
                continue
            
            c_i = comb(n,2)
            ans += c_i*total_sub_ans
            total_sub_ans += c_i
        
        return ans%(10**9 + 7)

#更python的写法:学习
from collections import Counter

class Solution:
    def countTrapezoids(self, points: list[list[int]]) -> int:
        y = Counter(p[1] for p in points)

        basis = 0
        ans = 0

        for c in y.values():
            k = c*(c-1)//2
            ans += k * basis
            basis += k
        
        return ans % 1_000_000_007
    
#另一种思路 利用完全平方公式求组合数 


def count_horizontal_trapezoids(points: list[list[int]]) -> int:
    # 1. 直接统计每个 y 坐标出现的次数
    y_counts = Counter(y for _, y in points)
    
    # 2. 算出每层的组合数 c_i
    c_list = [comb(k, 2) for k in y_counts.values() if k >= 2]
    
    # 3. 套公式：(和的平方 - 平方的和) // 2
    total_sum = sum(c_list)
    sq_sum = sum(c * c for c in c_list)
    
    return (total_sum * total_sum - sq_sum) // 2