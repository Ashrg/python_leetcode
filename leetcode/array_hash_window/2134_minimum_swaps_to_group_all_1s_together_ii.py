"""
2134. 最少交换次数来组合所有的 1 II
交换 定义为选中一个数组中的两个 互不相同 的位置并交换二者的值。

环形 数组是一个数组，可以认为 第一个 元素和 最后一个 元素 相邻 。

给你一个 二进制环形 数组 nums ，返回在 任意位置 将数组中的所有 1 聚集在一起需要的最少交换次数。

 

示例 1：

输入：nums = [0,1,0,1,1,0,0]
输出：1
解释：这里列出一些能够将所有 1 聚集在一起的方案：
[0,0,1,1,1,0,0] 交换 1 次。
[0,1,1,1,0,0,0] 交换 1 次。
[1,1,0,0,0,0,1] 交换 2 次（利用数组的环形特性）。
无法在交换 0 次的情况下将数组中的所有 1 聚集在一起。
因此，需要的最少交换次数为 1 。
示例 2：

输入：nums = [0,1,1,1,0,0,1,1,0]
输出：2
解释：这里列出一些能够将所有 1 聚集在一起的方案：
[1,1,1,0,0,0,0,1,1] 交换 2 次（利用数组的环形特性）。
[1,1,1,1,1,0,0,0,0] 交换 2 次。
无法在交换 0 次或 1 次的情况下将数组中的所有 1 聚集在一起。
因此，需要的最少交换次数为 2 。
示例 3：

输入：nums = [1,1,0,0,1]
输出：0
解释：得益于数组的环形特性，所有的 1 已经聚集在一起。
因此，需要的最少交换次数为 0 。
 
"""

class Solution:
    def minSwaps(self, nums: list[int]) -> int:
        #思路 本质是找到最多1的子链 然后把其他1拼进去 环形的考虑首尾相连的地方拼接起来 化作找最大子串长度 再转换为长度为1数量的固定窗口求和(利用元素为1的特性)
        length = len(nums)
        count_one = sum(1 for num in nums if num == 1)
        if count_one == length:
            return 0
        
        max_one = 0
        sum_total = 0
        k = count_one
        nums_new = nums + nums[:length - 1]
        for num in nums_new[:k]:
            sum_total += num

        if sum_total == count_one:
            return 0
        
        max_one = sum_total
        for out_n, in_n in zip(nums_new[:2*length-k],nums_new[k:]):
            sum_total += in_n
            sum_total -= out_n
            if sum_total == k:
                return 0
            if sum_total > max_one:
                max_one = sum_total
        
        return k - max_one

#更高效利用list元素只有1和0的特性 
class Solution:
    def minSwaps(self, nums: list[int]) -> int:
        k, n = sum(nums), len(nums)
        if k == 0 or k == n or k == 1 or k == n - 1: return 0
        ans = count = k - sum(nums[:k])
        for x, y in zip(nums[k:] + nums[:k - 1], nums):
            count -= x - y
            ans = min(ans, count)
        return ans
