""" 
456. 132 模式
已解答
中等
相关标签
premium lock icon
相关企业
给你一个整数数组 nums ，数组中共有 n 个整数。132 模式的子序列 由三个整数 nums[i]、nums[j] 和 nums[k] 组成，并同时满足：i < j < k 和 nums[i] < nums[k] < nums[j] 。

如果 nums 中存在 132 模式的子序列 ，返回 true ；否则，返回 false 。

 

示例 1：

输入：nums = [1,2,3,4]
输出：false
解释：序列中不存在 132 模式的子序列。
示例 2：

输入：nums = [3,1,4,2]
输出：true
解释：序列中有 1 个 132 模式的子序列： [1, 4, 2] 。
示例 3：

输入：nums = [-1,3,2,0]
输出：true
解释：序列中有 3 个 132 模式的的子序列：[-1, 3, 2]、[-1, 3, 0] 和 [-1, 2, 0] 。
 

提示：

n == nums.length
1 <= n <= 2 * 105
-109 <= nums[i] <= 109
"""
from math import inf

#重要 

#单调栈思路 逆向遍历 维持存在遍历nums[i]前的(3,2)结构 更新2的最大值(贪心思想) 找得到1 < 2则自然成立 
#对栈的维护 栈中元素一定是非递增的 (维护(3,2)结构时就做到这点)
class Solution:
    def find132pattern(self, nums: list[int]) -> bool:
        st = []
        max_k = -inf        #存132中的2

        for x in reversed(nums):

            if x < max_k:  #先查132中的1 已经默认右边有32结构
                return True

            while st and st[-1] < x:
                max_k= max(max_k, st.pop())
            
            st.append(x)

        return False
            
#次解 不用单调栈 对"3"遍历 需要用到平衡树结构 遍历O(nlogn)
#若直接用list数据结构 由于删除的复杂度是O(n) 最后会变为O(n^2)的复杂度
from sortedcontainers import SortedList

class Solution:
    def find132pattern(self, nums: list[int]) -> bool:
        n = len(nums)
        if n < 3:
            return False

        left_min = nums[0]                 # 左侧最小值（候选的 "1"）
        right_all = SortedList(nums[2:])   # j 从 1 开始，右侧元素从下标 2 开始

        for j in range(1, n - 1):
            if left_min < nums[j]:
                # 在右侧找严格大于 left_min 的最小元素
                idx = right_all.bisect_right(left_min)
                if idx < len(right_all) and right_all[idx] < nums[j]:
                    return True
            # 更新左侧最小值，并把下一个要变成 j 的元素移出右侧集合
            left_min = min(left_min, nums[j])
            right_all.remove(nums[j + 1])

        return False
    
#变种 返回(132)的数量   精确计数，标准做法是 容斥原理 + 树状数组  
#132数量 =  A:(1,2)(1,3)数量和 -  B:(123)数量和
#A的计算 固定 i，设它右边严格大于 nums[i] 的元素个数为 right_larger[i]，从中任选两个的组合数就是
#B的计算 固定中间的 j，左边任意选一个严格小于 nums[j] 的数（共 left_smaller[j] 个），右边任意选一个大于等于 nums[j] 的数（共 right_ge[j] 个），乘法原理直接相乘即可。
from bisect import bisect_left

class BIT:
    def __init__(self, n: int):
        self.tree = [0] * (n + 1)

    def add(self, i: int, delta: int) -> None:
        while i < len(self.tree):
            self.tree[i] += delta
            i += i & -i

    def query(self, i: int) -> int:
        s = 0
        while i > 0:
            s += self.tree[i]
            i -= i & -i
        return s

class Solution:
    def count132pattern(self, nums: list[int]) -> int:
        n = len(nums)
        # 1. 离散化：把任意大小的数值映射到 1 ~ m 的排名
        sorted_vals = sorted(set(nums))
        m = len(sorted_vals)
        ranks = [bisect_left(sorted_vals, x) + 1 for x in nums]

        # 2. 从左往右扫：统计每个位置左侧严格小于它的个数
        bit = BIT(m)
        left_smaller = [0] * n
        for i, r in enumerate(ranks):
            left_smaller[i] = bit.query(r - 1)
            bit.add(r, 1)

        # 3. 从右往左扫：统计每个位置右侧严格大于、大于等于它的个数
        bit = BIT(m)
        right_larger = [0] * n
        right_ge = [0] * n
        for i in range(n - 1, -1, -1):
            r = ranks[i]
            seen = n - 1 - i  # 右侧已经遍历过的元素总数
            right_larger[i] = seen - bit.query(r)
            right_ge[i] = seen - bit.query(r - 1)
            bit.add(r, 1)

        # 4. 套用容斥公式
        total_1xx = sum(c * (c - 1) // 2 for c in right_larger)
        total_123_or_122 = sum(ls * rge for ls, rge in zip(left_smaller, right_ge))
        return total_1xx - total_123_or_122