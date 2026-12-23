"""
871. 最低加油次数
困难
汽车从起点出发驶向目的地，该目的地位于出发位置东面 target 英里处。

沿途有加油站，用数组 stations 表示。其中 stations[i] = [position_i, fuel_i] 表示第 i 个加油站位于出发位置东面 position_i 英里处，并且有 fuel_i 升汽油。

假设汽车油箱的容量是无限的，其中最初有 startFuel 升燃料。它每行驶 1 英里就会用掉 1 升汽油。当汽车到达加油站时，它可能停下来加油，将所有汽油从加油站转移到汽车中。

为了到达目的地，汽车所必要的最低加油次数是多少？如果无法到达目的地，则返回 -1 。

注意：如果汽车到达加油站时剩余燃料为 0，它仍然可以在那里加油。如果汽车到达目的地时剩余燃料为 0，仍然认为它已经到达目的地。

示例 1：
输入：target = 1, startFuel = 1, stations = []
输出：0
解释：可以在不加油的情况下到达目的地。

示例 2：
输入：target = 100, startFuel = 1, stations = [[10,100]]
输出：-1
解释：无法抵达目的地，甚至无法到达第一个加油站。

示例 3：
输入：target = 100, startFuel = 10, stations = [[10,60],[20,30],[30,30],[60,40]]
输出：2
解释：
出发时有 10 升燃料。
开车来到距起点 10 英里处的加油站，消耗 10 升燃料。将汽油从 0 升加到 60 升。
然后，从 10 英里处的加油站开到 60 英里处的加油站（消耗 50 升燃料），
并将汽油从 10 升加到 50 升。然后开车抵达目的地。
沿途在两个加油站停靠，所以返回 2 。

提示：
1 <= target, startFuel <= 10^9
0 <= stations.length <= 500
1 <= position_i < position_{i+1} < target
1 <= fuel_i < 10^9
"""

import heapq
from typing import List


# 解法一：最大堆反悔贪心（沿途先存备选油箱，不够走时再挑最大的补加，时间 O(n log n)，空间 O(n)）
class Solution:
    def minRefuelStops(self, target: int, startFuel: int, stations: List[List[int]]) -> int:
        max_h = []  # 已路过但尚未加油的加油站油量（存相反数）
        reach = startFuel
        ans = 0
        idx = 0
        n = len(stations)

        while reach < target:
            while idx < n and stations[idx][0] <= reach:
                heapq.heappush(max_h, -stations[idx][1])
                idx += 1
            if not max_h:
                return -1
            reach += -heapq.heappop(max_h)
            ans += 1
        return ans


# 解法二：一维动态规划（dp[j] = 加 j 次油能到的最远距离，0-1 背包倒序转移，时间 O(n^2)，空间 O(n)）
class SolutionDP:
    def minRefuelStops(self, target: int, startFuel: int, stations: List[List[int]]) -> int:
        n = len(stations)
        dp = [startFuel] + [0] * n
        for i, (pos, fuel) in enumerate(stations):
            for j in range(i, -1, -1):
                if dp[j] >= pos:
                    dp[j + 1] = max(dp[j + 1], dp[j] + fuel)
        for j, max_dist in enumerate(dp):
            if max_dist >= target:
                return j
        return -1
