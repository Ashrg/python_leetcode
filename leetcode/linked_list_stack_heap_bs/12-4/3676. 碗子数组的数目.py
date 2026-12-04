""" 
3676. 碗子数组的数目
中等
相关标签
premium lock icon
相关企业
提示
给你一个整数数组 nums，包含 互不相同 的元素。

nums 的一个子数组 nums[l...r] 被称为 碗（bowl），如果它满足以下条件：

子数组的长度至少为 3。也就是说，r - l + 1 >= 3。
其两端元素的 最小值 严格大于 中间所有元素的 最大值。也就是说，min(nums[l], nums[r]) > max(nums[l + 1], ..., nums[r - 1])。
返回 nums 中 碗 子数组的数量。

子数组 是数组中连续的元素序列。
 

示例 1:

输入: nums = [2,5,3,1,4]

输出: 2

解释:

碗子数组是 [3, 1, 4] 和 [5, 3, 1, 4]。

[3, 1, 4] 是一个碗，因为 min(3, 4) = 3 > max(1) = 1。
[5, 3, 1, 4] 是一个碗，因为 min(5, 4) = 4 > max(3, 1) = 3。
示例 2:

输入: nums = [5,1,2,3,4]

输出: 3

解释:

碗子数组是 [5, 1, 2]、[5, 1, 2, 3] 和 [5, 1, 2, 3, 4]。

示例 3:

输入: nums = [1000000000,999999999,999999998]

输出: 0

解释:

没有子数组是碗。


"""
#思路解析 先找左最近最大值与右最近最大值 发现要求的区间是 [左最大值,右最大值]为原始数组子数组的情况 转换为遍历元素找符合条件的数目
class Solution:
    def bowlSubarrays(self, nums: list[int]) -> int:
        def right_left_greater(nums, n):
            left = [-1]*n 
            right = [n]*n 
            st1 = []
            st2 = []

            for i,x in enumerate(nums):
                while st1 and nums[st1[-1]] <= x:  # 如果求严格小于，改成 >=
                    st1.pop()
                if st1:
                    left[i] = st1[-1]
                st1.append(i)

                while st2 and nums[st2[-1]] < x:
                    right[st2.pop()] = i
                st2.append(i)

            return left, right

        n = len(nums)
        left, right = right_left_greater(nums, n)
        bowl_set: set[tuple[int, int]] = set()
        ans = 0
        for i in range(n):
            if left[i] > -1 and right[i] < n:
                #bowl_set.append([left[i],right[i]])
                ans += 1
        return ans
    
#另一种解法

class Solution:
    def bowlSubarrays(self, nums: list[int]) -> int:
        ans = 0
        st = []
        for x in nums:
            while st and st[-1] < x:
                st.pop()
                if st:
                    ans += 1
            st.append(x)
        return ans