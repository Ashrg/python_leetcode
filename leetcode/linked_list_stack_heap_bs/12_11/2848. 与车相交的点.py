""" 
2848. 与车相交的点
已解答
简单
相关标签
premium lock icon
相关企业
提示
给你一个下标从 0 开始的二维整数数组 nums 表示汽车停放在数轴上的坐标。对于任意下标 i，nums[i] = [starti, endi] ，其中 starti 是第 i 辆车的起点，endi 是第 i 辆车的终点。

返回数轴上被车 任意部分 覆盖的整数点的数目。

 

示例 1：

输入：nums = [[3,6],[1,5],[4,7]]
输出：7
解释：从 1 到 7 的所有点都至少与一辆车相交，因此答案为 7 。
示例 2：

输入：nums = [[1,3],[5,8]]
输出：7
解释：1、2、3、5、6、7、8 共计 7 个点满足至少与一辆车相交，因此答案为 7 。
 

提示：

1 <= nums.length <= 100
nums[i].length == 2
1 <= starti <= endi <= 100
"""
from itertools import accumulate
class Solution:
    def numberOfPoints(self, nums: list[list[int]]) -> int:
        hash_set = {i:0 for i in range(1, 101)}

        for start, end in nums:
            for point in range(start, end + 1):
                hash_set[point] = 1
        
        return sum(hash_set.values())
#用accumulate的结果数组来代表有没有覆盖
class Solution:
    def numberOfPoints(self, nums: list[list[int]]) -> int:
        max_end = max(end for _, end in nums)
        diff = [0] * (max_end + 2)  # 注意下面有 end+1
        for start, end in nums:
            diff[start] += 1
            diff[end + 1] -= 1
        count = 0
        for s in accumulate(diff):
            if s > 0:
                count += 1
        return count
#排序+合并区间 
class Solution:
    def numberOfPoints(self, nums: list[list[int]]) -> int:
        # 1. 按区间起点从小到大排序
        nums.sort(key=lambda x: x[0])
        
        total_points = 0
        cur_start, cur_end = nums[0]  # 当前正在合并的区间边界
        
        # 2. 遍历后续区间，判断是否能与当前区间合并
        for start, end in nums[1:]:
            if start <= cur_end:
                # 有重叠（或端点刚好相接）：向右扩展当前区间的终点
                cur_end = max(cur_end, end)
            else:
                # 彻底断开：结算上一段区间的点数，开启一段新区间
                total_points += cur_end - cur_start + 1
                cur_start, cur_end = start, end
                
        # 3. 别忘了加上最后一段合并后区间的点数
        total_points += cur_end - cur_start + 1
        
        return total_points
