""" 
1703. 得到连续 K 个 1 的最少相邻交换次数
已解答
困难
相关标签
premium lock icon
相关企业
提示
给你一个整数数组 nums 和一个整数 k 。 nums 仅包含 0 和 1 。每一次移动，你可以选择 相邻 两个数字并将它们交换。

请你返回使 nums 中包含 k 个 连续 1 的 最少 交换次数。

 

示例 1：

输入：nums = [1,0,0,1,0,1], k = 2
输出：1
解释：在第一次操作时，nums 可以变成 [1,0,0,0,1,1] 得到连续两个 1 。
示例 2：

输入：nums = [1,0,0,0,0,0,1,1], k = 3
输出：5
解释：通过 5 次操作，最左边的 1 可以移到右边直到 nums 变为 [0,0,0,0,0,1,1,1] 。
示例 3：

输入：nums = [1,1,0,1], k = 2
输出：0
解释：nums 已经有连续 2 个 1 了。

"""
from collections import accumulate

class Solution:
    def minMoves(self, nums: list[int], k: int) -> int:
        q = [idx - i for i, idx in enumerate(idx for idx, val in enumerate(nums) if val == 1)]
        m = len(q)
        
        # 2. 先直接算出第一个窗口 [0, k - 1] 到其中位数的初始总代价
        mid = (k - 1) // 2
        cur = sum(abs(q[i] - q[mid]) for i in range(k))
        ans = cur
        
        # 3. 窗口整体右移：每次从 [left - 1, right - 1] 变成 [left, right]
        for right in range(k, m):
            left = right - k + 1
            # 第一步：右端纳入 q[right]（此时临时窗口为 [left - 1, right]）
            cur += q[right] - q[(left - 1 + right) // 2]
            # 第二步：左端移出 q[left - 1]（窗口收缩为 [left, right]）
            cur -= q[(left + right) // 2] - q[left - 1]
            
            ans = min(ans, cur)
            
        return ans

class Solution:
    def minMoves(self, nums: list[int], k: int) -> int:
        # 1. 构造变换序列 q[i] = p[i] - i
        # p[i] 是第 i 个 '1' 在原数组中的下标，减去排队身位 i 后，q 天然非递减有序
        q = [idx - i for i, idx in enumerate(idx for idx, val in enumerate(nums) if val == 1)]
        
        # 2. 计算长度为 m + 1 的前缀和数组，支持 O(1) 区间求和
        m = len(q)
        prefix = list(accumulate(q, initial=0))
        
        ans = float('inf')
        
        # 3. 枚举所有长度为 k 的固定窗口 [left, right]
        for left in range(m - k + 1):
            right = left + k - 1
            mid = (left + right) // 2
            median = q[mid]
            
            # 左半边 [left, mid - 1] 补齐到 median 的总代价
            left_cost = median * (mid - left) - (prefix[mid] - prefix[left])
            # 右半边 [mid + 1, right] 削减到 median 的总代价
            right_cost = (prefix[right + 1] - prefix[mid + 1]) - (right - mid) * median
            
            ans = min(ans, left_cost + right_cost)
            
        return ans


class Solution:
    def minMoves(self, nums: list[int], k: int) -> int:
        if k == 1:
            return 0
            
        n = len(nums)
        m_rank = (k - 1) // 2  # 中位数是窗口内的第 m_rank 个 '1'（从 0 开始计数）
        
        # 1. 找到第一个窗口的三个锚点指针：left, mid, right，并计算初始代价 cur
        left = mid = right = -1
        ones_count = 0
        cur = 0
        
        for i, val in enumerate(nums):
            if val == 1:
                if ones_count == 0:
                    left = i
                if ones_count == m_rank:
                    mid = i
                if ones_count == k - 1:
                    right = i
                    break
                ones_count += 1
                
        # 计算第一个窗口内所有 '1' 紧贴 mid 的初始交换次数
        rank = 0
        for i in range(left, right + 1):
            if nums[i] == 1:
                if rank < m_rank:
                    # 左侧的 '1' 需要紧挨在 mid 左边，目标位置是 mid - (m_rank - rank)
                    cur += (mid - i) - (m_rank - rank)
                elif rank > m_rank:
                    # 右侧的 '1' 需要紧挨在 mid 右边，目标位置是 mid + (rank - m_rank)
                    cur += (i - mid) - (rank - m_rank)
                rank += 1
                
        ans = cur
        
        # 辅助函数：将指针 p 移动到下一个 '1' 的位置
        def next_one(p: int) -> int:
            p += 1
            while p < n and nums[p] == 0:
                p += 1
            return p
            
        # 2. 三指针同步向后跳动，每次维护新的 k 个 '1' 窗口
        while True:
            new_right = next_one(right)
            if new_right == n:
                break
            new_mid = next_one(mid)
            new_left = next_one(left)
            
            # 增量更新（排队身位常数在加减中恰好完全抵消）
            if k % 2 == 1:
                cur += (new_right - mid) - (new_mid - left)
            else:
                cur += (new_right - new_mid) - (new_mid - left)
                
            ans = min(ans, cur)
            left, mid, right = new_left, new_mid, new_right
            
        return ans