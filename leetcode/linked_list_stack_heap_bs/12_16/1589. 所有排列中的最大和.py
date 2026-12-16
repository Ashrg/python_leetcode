""" 
1589. 所有排列中的最大和
已解答
中等
相关标签
premium lock icon
相关企业
提示
有一个整数数组 nums ，和一个查询数组 requests ，其中 requests[i] = [starti, endi] 。第 i 个查询求 nums[starti] + nums[starti + 1] + ... + nums[endi - 1] + nums[endi] 的结果 ，starti 和 endi 数组索引都是 从 0 开始 的。

你可以任意排列 nums 中的数字，请你返回所有查询结果之和的最大值。

由于答案可能会很大，请你将它对 109 + 7 取余 后返回。

 

示例 1：

输入：nums = [1,2,3,4,5], requests = [[1,3],[0,1]]
输出：19
解释：一个可行的 nums 排列为 [2,1,3,4,5]，并有如下结果：
requests[0] -> nums[1] + nums[2] + nums[3] = 1 + 3 + 4 = 8
requests[1] -> nums[0] + nums[1] = 2 + 1 = 3
总和为：8 + 3 = 11。
一个总和更大的排列为 [3,5,4,2,1]，并有如下结果：
requests[0] -> nums[1] + nums[2] + nums[3] = 5 + 4 + 2 = 11
requests[1] -> nums[0] + nums[1] = 3 + 5  = 8
总和为： 11 + 8 = 19，这个方案是所有排列中查询之和最大的结果。
示例 2：

输入：nums = [1,2,3,4,5,6], requests = [[0,1]]
输出：11
解释：一个总和最大的排列为 [6,5,4,3,2,1] ，查询和为 [11]。
示例 3：

输入：nums = [1,2,3,4,5,10], requests = [[0,2],[1,3],[1,1]]
输出：47
解释：一个和最大的排列为 [4,10,5,3,2,1] ，查询结果分别为 [19,18,10]。

"""
from itertools import accumulate
#每一个被request区间扫到的记一个次数 结果最大时候相当于 在计数最大的地方放入最大的数(贪心)
def maxSumRangeQuery(self, nums: list[int], requests: list[list[int]]) -> int:
        MOD = 10**9 + 7
        n = len(nums)

        diff = [0] * (n + 1)
        for start, end in requests:
            diff[start] += 1
            diff[end + 1] -= 1
        
        count = list(accumulate(diff))[:n]

        nums.sort(reverse=True)
        count.sort(reverse=True)
        
        ans = 0
        for i in range(n):
            ans = (ans + nums[i] * count[i]) % MOD
        
        return ans
    
#。利用值域有界的特点，可以用桶计数替代比较排序
class Solution:
    def maxSumRangeQuery(self, nums: list[int], requests: list[list[int]]) -> int:
        MOD = 10**9 + 7
        n = len(nums)
        
        diff = [0] * (n + 1)
        for s, e in requests:
            diff[s] += 1
            diff[e + 1] -= 1
            
        max_val = max(max(nums), len(requests))
        cnt_num = [0] * (max_val + 1)   # 统计 nums 中各数值出现次数
        cnt_freq = [0] * (max_val + 1)  # 统计各查询频次出现次数
        
        cur = 0
        for i in range(n):
            cur += diff[i]
            if cur > 0:
                cnt_freq[cur] += 1
            if nums[i] > 0:
                cnt_num[nums[i]] += 1
                
        # 双指针从大到小贪心匹配
        ans = 0
        i = j = max_val
        while i > 0 and j > 0:
            if cnt_num[i] == 0:
                i -= 1
            elif cnt_freq[j] == 0:
                j -= 1
            else:
                take = min(cnt_num[i], cnt_freq[j])
                ans = (ans + i * j * take) % MOD
                cnt_num[i] -= take
                cnt_freq[j] -= take
                
        return ans