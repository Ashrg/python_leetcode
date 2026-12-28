"""
787. K 站中转内最便宜的航班
中等
有 n 个城市通过一些航班连接。给你一个数组 flights ，其中 flights[i] = [fromi, toi, pricei] ，表示该航班都从城市 fromi 开始，以价格 pricei 抵达 toi。

现在给定所有的城市和航班，以及出发城市 src 和目的地 dst，你的任务是找到出一条最多经过 k 站中转的路线，使得从 src 到 dst 的 价格最便宜 ，并返回该价格。 如果不存在这样的路线，则输出 -1。

示例 1：
输入:
n = 4, flights = [[0,1,100],[1,2,100],[2,0,100],[1,3,600],[2,3,200]], src = 0, dst = 3, k = 1
输出: 700

示例 2：
输入:
n = 3, flights = [[0,1,100],[1,2,100],[0,2,500]], src = 0, dst = 2, k = 1
输出: 200

示例 3：
输入:
n = 3, flights = [[0,1,100],[1,2,100],[0,2,500]], src = 0, dst = 2, k = 0
输出: 500

提示：
1 <= n <= 100
0 <= flights.length <= (n * (n - 1) / 2)
flights[i].length == 3
0 <= fromi, toi < n
fromi != toi
1 <= pricei <= 10^4
航班没有重复，且不存在自环
0 <= src, dst, k < n
src != dst
"""

import heapq
from typing import List


# 解法一：Bellman-Ford 分层松弛（最多 k+1 条边，每轮基于上一轮快照更新防串层，时间 O(kE)，空间 O(n)）
class Solution:
    def findCheapestPrice(
        self, n: int, flights: List[List[int]], src: int, dst: int, k: int
    ) -> int:
        inf = float("inf")
        dist = [inf] * n
        dist[src] = 0

        for _ in range(k + 1):
            nxt = dist[:]
            changed = False
            for u, v, w in flights:
                if dist[u] + w < nxt[v]:
                    nxt[v] = dist[u] + w
                    changed = True
            dist = nxt
            if not changed:
                break

        return -1 if dist[dst] == inf else dist[dst]


# 解法二：步数剪枝 Dijkstra（按花费升序出堆，仅当到达 u 的步数严格更少时才继续扩展）
class SolutionDijkstra:
    def findCheapestPrice(
        self, n: int, flights: List[List[int]], src: int, dst: int, k: int
    ) -> int:
        adj = [[] for _ in range(n)]
        for u, v, w in flights:
            adj[u].append((v, w))

        # min_steps[u] 记录已以更低/相等花费出堆到达 u 的最少边数
        min_steps = [k + 2] * n
        h = [(0, src, 0)]  # (cost, city, edges_used)

        while h:
            cost, u, steps = heapq.heappop(h)
            if u == dst:
                return cost
            if steps > k or steps >= min_steps[u]:
                continue
            min_steps[u] = steps
            for v, w in adj[u]:
                if steps + 1 < min_steps[v]:
                    heapq.heappush(h, (cost + w, v, steps + 1))
        return -1
