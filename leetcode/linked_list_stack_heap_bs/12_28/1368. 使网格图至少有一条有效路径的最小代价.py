"""
1368. 使网格图至少有一条有效路径的最小代价
困难
给你一个 m x n 的网格图 grid 。 grid 中每个格子都有一个数字，对应着从该格子出发下一步走的方向。 grid[i][j] 中的数字可能为以下几种情况：
- 1 ，下一步往右走，也就是你会从 grid[i][j] 走到 grid[i][j + 1]
- 2 ，下一步往左走，也就是你会从 grid[i][j] 走到 grid[i][j - 1]
- 3 ，下一步往下走，也就是你会从 grid[i][j] 走到 grid[i + 1][j]
- 4 ，下一步往上走，也就是你会从 grid[i][j] 走到 grid[i - 1][j]

注意网格图中可能会有 无效数字 ，因为它们可能指向 grid 以外的区域。

一开始，你会从最左上角的格子 (0,0) 出发。我们定义一条 有效路径 为从格子 (0,0) 出发，每一步都顺着数字对应方向走，最终在最右下角的格子 (m - 1, n - 1) 结束的路径。有效路径 不需要是最短路径 。

你可以花费 cost = 1 的代价修改一个格子中的数字，但每个格子中的数字 只能修改一次 。

请你返回让网格图至少有一条有效路径的最小代价。

示例 1：
输入：grid = [[1,1,1,1],[2,2,2,2],[1,1,1,1],[2,2,2,2]]
输出：3

示例 2：
输入：grid = [[1,1,3],[3,2,2],[1,1,4]]
输出：0

示例 3：
输入：grid = [[1,2],[4,3]]
输出：1

提示：
m == grid.length
n == grid[i].length
1 <= m, n <= 100
"""

from collections import deque
import heapq
from typing import List


# 解法一：0-1 BFS（双端队列：0 权边入队首、1 权边入队尾，严格线性时间 O(mn)，空间 O(mn)）
class Solution:
    def minCost(self, grid: List[List[int]]) -> int:
        m, n = len(grid), len(grid[0])
        dirs = ((0, 1), (0, -1), (1, 0), (-1, 0))  # 对应 1:右 2:左 3:下 4:上
        inf = float("inf")
        dist = [[inf] * n for _ in range(m)]
        vis = [[False] * n for _ in range(m)]
        dist[0][0] = 0
        q = deque([(0, 0)])

        while q:
            r, c = q.popleft()
            if vis[r][c]:
                continue
            vis[r][c] = True
            if r == m - 1 and c == n - 1:
                return dist[r][c]

            d = dist[r][c]
            for d_id, (dr, dc) in enumerate(dirs, 1):
                nr, nc = r + dr, c + dc
                if 0 <= nr < m and 0 <= nc < n:
                    w = 0 if grid[r][c] == d_id else 1
                    nd = d + w
                    if nd < dist[nr][nc]:
                        dist[nr][nc] = nd
                        if w == 0:
                            q.appendleft((nr, nc))
                        else:
                            q.append((nr, nc))
        return dist[m - 1][n - 1]


# 解法二：堆优化 Dijkstra（通用非负权最短路对照，时间 O(mn log(mn))，空间 O(mn)）
class SolutionDijkstra:
    def minCost(self, grid: List[List[int]]) -> int:
        m, n = len(grid), len(grid[0])
        dirs = ((0, 1), (0, -1), (1, 0), (-1, 0))
        inf = float("inf")
        dist = [[inf] * n for _ in range(m)]
        dist[0][0] = 0
        h = [(0, 0, 0)]

        while h:
            d, r, c = heapq.heappop(h)
            if d > dist[r][c]:
                continue
            if r == m - 1 and c == n - 1:
                return d
            for d_id, (dr, dc) in enumerate(dirs, 1):
                nr, nc = r + dr, c + dc
                if 0 <= nr < m and 0 <= nc < n:
                    nd = d + (0 if grid[r][c] == d_id else 1)
                    if nd < dist[nr][nc]:
                        dist[nr][nc] = nd
                        heapq.heappush(h, (nd, nr, nc))
        return dist[m - 1][n - 1]
