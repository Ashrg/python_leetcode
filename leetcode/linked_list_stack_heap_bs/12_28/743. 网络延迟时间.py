"""
743. 网络延迟时间
中等
有 n 个网络节点，标记为 1 到 n。

给你一个列表 times，表示信号经过 有向 边的传递时间。 times[i] = (ui, vi, wi)，其中 ui 是源节点，vi 是目标节点， wi 是一个信号从源节点传递到目标节点的时间。

现在，从某个节点 K 发出一个信号。需要多久才能使所有节点都收到信号？如果不能使所有节点收到信号，返回 -1 。

示例 1：
输入：times = [[2,1,1],[2,3,1],[3,4,1]], n = 4, k = 2
输出：2

示例 2：
输入：times = [[1,2,1]], n = 2, k = 1
输出：1

示例 3：
输入：times = [[1,2,1]], n = 2, k = 2
输出：-1

提示：
1 <= k <= n <= 100
1 <= times.length <= 6000
times[i].length == 3
1 <= ui, vi <= n
ui != vi
0 <= wi <= 100
所有 (ui, vi) 对都 互不相同（即，不含重复边）
"""

import heapq
from typing import List


# 解法一：堆优化 Dijkstra（稀疏图标准模板，时间 O(E log V)，空间 O(V + E)）
class Solution:
    def networkDelayTime(self, times: List[List[int]], n: int, k: int) -> int:
        adj = [[] for _ in range(n + 1)]
        for u, v, w in times:
            adj[u].append((v, w))

        inf = float("inf")
        dist = [inf] * (n + 1)
        dist[k] = 0
        h = [(0, k)]

        while h:
            d, u = heapq.heappop(h)
            if d > dist[u]:
                continue
            for v, w in adj[u]:
                nd = d + w
                if nd < dist[v]:
                    dist[v] = nd
                    heapq.heappush(h, (nd, v))

        ans = max(dist[1:])
        return -1 if ans == inf else ans


# 解法二：朴素 Dijkstra（不建堆，每轮扫最小未确定点，稠密图 E ≈ V^2 时最优，时间 O(V^2)）
class SolutionDense:
    def networkDelayTime(self, times: List[List[int]], n: int, k: int) -> int:
        inf = float("inf")
        g = [[inf] * (n + 1) for _ in range(n + 1)]
        for u, v, w in times:
            g[u][v] = w

        dist = [inf] * (n + 1)
        dist[k] = 0
        done = [False] * (n + 1)

        for _ in range(n):
            u = -1
            for i in range(1, n + 1):
                if not done[i] and (u == -1 or dist[i] < dist[u]):
                    u = i
            if dist[u] == inf:
                return -1
            done[u] = True
            du = dist[u]
            for v in range(1, n + 1):
                if du + g[u][v] < dist[v]:
                    dist[v] = du + g[u][v]

        return max(dist[1:])


# 解法三：Floyd-Warshall 全源最短路（n <= 100 时可一次求全部点对最短路，时间 O(V^3)）
class SolutionFloyd:
    def networkDelayTime(self, times: List[List[int]], n: int, k: int) -> int:
        inf = float("inf")
        dist = [[inf] * (n + 1) for _ in range(n + 1)]
        for i in range(1, n + 1):
            dist[i][i] = 0
        for u, v, w in times:
            dist[u][v] = w

        for m in range(1, n + 1):
            for i in range(1, n + 1):
                if dist[i][m] == inf:
                    continue
                for j in range(1, n + 1):
                    nd = dist[i][m] + dist[m][j]
                    if nd < dist[i][j]:
                        dist[i][j] = nd

        ans = max(dist[k][1:])
        return -1 if ans == inf else ans
