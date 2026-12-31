"""
47. 全排列 II
中等
给定一个可包含重复数字的序列 nums ，按任意顺序 返回所有不重复的全排列。

示例 1：
输入：nums = [1,1,2]
输出：
[[1,1,2],
 [1,2,1],
 [2,1,1]]

示例 2：
输入：nums = [1,2,3]
输出：[[1,2,3],[1,3,2],[2,1,3],[2,3,1],[3,1,2],[3,2,1]]

提示：
1 <= nums.length <= 8
-10 <= nums[i] <= 10
"""

from collections import Counter
from typing import List


# 解法一：排序 + used 数组 + 同层剪枝（最经典通用模板，时间 O(n * n!)，空间 O(n)）
class Solution:
    def permuteUnique(self, nums: List[int]) -> List[List[int]]:
        nums.sort()
        n = len(nums)
        used = [False] * n
        path = []
        ans = []

        def dfs() -> None:
            if len(path) == n:
                ans.append(path.copy())
                return
            for i in range(n):
                if used[i]:
                    continue
                # 相同元素只允许按从左到右顺序首次选用，避免同层重复分支
                if i > 0 and nums[i] == nums[i - 1] and not used[i - 1]:
                    continue
                used[i] = True
                path.append(nums[i])
                dfs()
                path.pop()
                used[i] = False

        dfs()
        return ans


# 解法二：频次 Counter 回溯（按不同值枚举，天然无需排序与相邻去重判断）
class SolutionCounter:
    def permuteUnique(self, nums: List[int]) -> List[List[int]]:
        n = len(nums)
        cnt = Counter(nums)
        path = []
        ans = []

        def dfs() -> None:
            if len(path) == n:
                ans.append(path.copy())
                return
            for x in cnt:
                if cnt[x] == 0:
                    continue
                cnt[x] -= 1
                path.append(x)
                dfs()
                path.pop()
                cnt[x] += 1

        dfs()
        return ans


# 解法三：迭代字典序下一个排列（O(1) 额外状态，无需递归，对应 LC 31 思想）
class SolutionNextPermutation:
    def permuteUnique(self, nums: List[int]) -> List[List[int]]:
        nums.sort()
        n = len(nums)
        ans = [nums.copy()]

        while True:
            i = n - 2
            while i >= 0 and nums[i] >= nums[i + 1]:
                i -= 1
            if i < 0:
                break
            j = n - 1
            while nums[j] <= nums[i]:
                j -= 1
            nums[i], nums[j] = nums[j], nums[i]
            # 反转后缀使其变为最小字典序
            l, r = i + 1, n - 1
            while l < r:
                nums[l], nums[r] = nums[r], nums[l]
                l += 1
                r -= 1
            ans.append(nums.copy())
        return ans
