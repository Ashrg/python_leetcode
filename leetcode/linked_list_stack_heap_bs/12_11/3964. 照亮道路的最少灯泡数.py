""" 
3964. 照亮道路的最少灯泡数
给你一个长度为 n 的整数数组 lights，表示一条路上从 0 到 n - 1 有 n 个位置。

对于每个位置 i：

如果 lights[i] = v，其中 v > 0，则在位置 i 有一个正常工作的灯泡，它 照亮 从 max(0, i - v) 到 min(n - 1, i + v)（包含边界）的每个位置。
如果 lights[i] = 0，则在位置 i 没有正常工作的灯泡。
如果一个位置被 至少 一个正常工作的灯泡照亮，则该位置是 可见的 。

你可以在 任意 位置安装 额外的 灯泡。每个安装在位置 j 的额外灯泡将照亮从 max(0, j - 1) 到 min(n - 1, j + 1)（包含边界）的位置。

返回使路上 每个 位置都可见所需安装的最少额外灯泡数量。

 

示例 1：

输入： lights = [0,0,0,0]

输出： 2

解释：

一种最优放置方案是：

在位置 1 安装一个额外的灯泡，照亮位置 [0, 1, 2]。
在位置 3 安装一个额外的灯泡，照亮位置 [2, 3]。
因此，所需的最少额外灯泡数量为 2。

示例 2：

输入： lights = [0,0,0,2,0]

输出： 1

解释：

因为 lights[3] = 2，所以位置 3 正常工作的灯泡照亮了位置 [1, 2, 3, 4]。
在位置 1 安装一个额外的灯泡照亮了位置 [0, 1, 2]，使每个位置都可见。
因此，所需的最少额外灯泡数量为 1。

"""
from itertools import accumulate
#差分构造出光照的数组 在无光的地方用最优方式补灯泡(此题明显是在无光的下一个位置安装灯泡最优)
class Solution:
    def minLights(self, lights: list[int]) -> int:
        #先用差分构造出实际的照亮范围 
        n = len(lights)
        diff = [0]*(n + 1)

        for i, v in enumerate(lights):
            if v > 0:
                left = max(0, i-v)
                right = min(n -1, i + v)
                diff[left] += v
                diff[right + 1] -= v
        
        s = list(accumulate(diff))

        ans = 0
        idx = 0
        while idx < n:
            if s[idx] > 0:
                idx += 1
            else:
                #尽可能少补灯是在第一个无光的下一个位置补 一次能扩展3格有光
                ans += 1
                idx += 3
        
        return ans


#O(1)空间纯贪心的解法 
class Solution:
    def minBulbs(self, lights: list[int]) -> int:
        n = len(lights)
        
        # 1. 从左向右扫描：处理所有灯泡的“向右照亮”范围 [i, i + v]
        reach_r = -1
        for i in range(n):
            v = lights[i]
            if v > 0:
                reach_r = max(reach_r, i + v)
            if i <= reach_r:
                # 编码标记为已照亮（负数），同时保留原值信息
                lights[i] = -v - 1
                
        # 2. 从右向左扫描：处理所有灯泡的“向左回溯照亮”范围 [i - v, i]
        reach_l = n
        for i in range(n - 1, -1, -1):
            # 还原出该位置原本的灯泡功率 v
            v = lights[i] if lights[i] >= 0 else -lights[i] - 1
            if v > 0:
                reach_l = min(reach_l, i - v)
            if i >= reach_l and lights[i] >= 0:
                lights[i] = -v - 1
                
        # 3. 贪心补额外灯泡：此时 lights[i] < 0 表示已亮，== 0 表示仍黑着
        ans = 0
        i = 0
        while i < n:
            if lights[i] < 0:
                i += 1
            else:
                # 遇到黑格子 i，在 i + 1 放额外灯泡可覆盖 i, i+1, i+2，直接跳 3 格
                ans += 1
                i += 3
                
        return ans
