""" 
2615. 等值距离和
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个下标从 0 开始的整数数组 nums。

现有一个长度等于 nums.length 的数组 arr 。对于满足 nums[j] == nums[i] 且 j != i 的所有 j ，arr[i] 等于所有 |i - j| 之和。如果不存在这样的 j ，则令 arr[i] 等于 0 。

返回数组 arr 。

 

示例 1：

输入：nums = [1,3,1,1,2]
输出：[5,0,3,4,0]
解释：
i = 0 ，nums[0] == nums[2] 且 nums[0] == nums[3] 。因此，arr[0] = |0 - 2| + |0 - 3| = 5 。 
i = 1 ，arr[1] = 0 因为不存在值等于 3 的其他下标。
i = 2 ，nums[2] == nums[0] 且 nums[2] == nums[3] 。因此，arr[2] = |2 - 0| + |2 - 3| = 3 。
i = 3 ，nums[3] == nums[0] 且 nums[3] == nums[2] 。因此，arr[3] = |3 - 0| + |3 - 2| = 4 。 
i = 4 ，arr[4] = 0 因为不存在值等于 2 的其他下标。
示例 2：

输入：nums = [0,5,3]
输出：[0,0,0]
解释：因为 nums 中的元素互不相同，对于所有 i ，都有 arr[i] = 0 。
 

提示：

1 <= nums.length <= 105
0 <= nums[i] <= 109
"""
#本质问题转换 先构建哈希表 发现就是求哈希表list的元素绝对值之和
from collections import defaultdict
class Solution:
    def distance(self, nums: list[int]) -> list[int]:
        seen = defaultdict(list)
        n = len(nums)
        for i in range(n):
            seen[nums[i]].append(i)
        
        result = [0]*n
        for lst in seen.values():
            n1 = len(lst)
            total = sum(lst)
            left_sum = 0
            
            for i,x in enumerate(lst):
                result[x] = (2 * i - n1) * x + total - 2 * left_sum
                left_sum += x
        
        return result

#省去list空间开销
class Solution:
    def distance(self, nums: list[int]) -> list[int]:
        n = len(nums)
        result = [0] * n
        
        # 第一遍：从左到右，累加左侧相同元素的距离
        cnt = defaultdict(int)
        sum_idx = defaultdict(int)
        for i, x in enumerate(nums):
            result[i] += i * cnt[x] - sum_idx[x]
            cnt[x] += 1
            sum_idx[x] += i
            
        # 第二遍：从右到左，累加右侧相同元素的距离
        cnt.clear()
        sum_idx.clear()
        for i in range(n - 1, -1, -1):
            x = nums[i]
            result[i] += sum_idx[x] - i * cnt[x]
            cnt[x] += 1
            sum_idx[x] += i
            
        return result