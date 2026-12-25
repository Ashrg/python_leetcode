"""
778. 水位上升的泳池中游泳
困难
在一个 n x n 的整数矩阵 grid 中，每一个方格的值 grid[i][j] 表示位置 (i, j) 的平台高度。

当开始下雨时，在时间为 t 时，水池中的水位为 t 。你可以从一个平台游向四周相邻的任意一个平台，但是前提是此时水位必须同时淹没这两个平台。假定你可以瞬间移动无限距离，也就是默认在方格内部游动是不耗时的。当然，在你游泳的时候你必须待在坐标方格里面。

你从坐标方格的左上平台 (0，0) 出发。返回 你到达坐标方格的右下平台 (n-1, n-1) 所需的最少时间 。

示例 1:
输入: grid = [[0,2],[1,3]]
输出: 3
解释:
时间为0时，你位于坐标方格的位置为 (0, 0)。
此时你不能游向任意方向，因为四个相邻方向平台的高度都大于当前时间为 0 时的水位。
等时间到达 3 时，你才可以平台 (0, 0) 游到 (1, 1)。因为此时的水位是 3，坐标方格中的平台没有高度大于 3 的，所以你可以从平台 (0, 0) 游到平台 (1, 1)。

示例 2:
输入: grid = [[0,1,2,3,4],[24,23,22,21,5],[12,13,14,15,16],[11,17,18,19,20],[10,9,8,7,6]]
输出: 16

提示:
n == grid.length
n == grid[i].length
1 <= n <= 50
0 <= grid[i][j] < n^2
grid[i][j] 中每个值 均无重复
"""

from collections import deque
import heapq
from typing import List


# 解法一：水位升序激活 + 并查集连通性（Kruskal 思想，利用高度是 0..n^2-1 排列免排序，时间 O(n^2 α(n^2))）
class Solution:
    def swimInWater(self, grid: List[List[int]]) -> int:
        n = len(grid)
        total = n * n
        pos = [None] * total
        for r in range(n):
            for c in range(n):
                pos[grid[r][c]] = (r, c)

        parent = list(range(total))
        size = [1] * total

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra == rb:
                return
            if size[ra] < size[rb]:
                ra, rb = rb, ra
            parent[rb] = ra
            size[ra] += size[rb]

        # 按水位 t 从小到大淹没格子，若高度通用不连续只需改为按 (grid[r][c], r, c) 排序
        for t in range(total):
            r, c = pos[t]
            u = r * n + c
            for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if 0 <= nr < n and 0 <= nc < n and grid[nr][nc] <= t:
                    union(u, nr * n + nc)
            if find(0) == find(total - 1):
                return t
        return total - 1


# 解法二：最小堆 Dijkstra（瓶颈最短路：路径最大高度最小化，时间 O(n^2 log n)，空间 O(n^2)）
class SolutionDijkstra:
    def swimInWater(self, grid: List[List[int]]) -> int:
        n = len(grid)
        dist = [[float("inf")] * n for _ in range(n)]
        dist[0][0] = grid[0][0]
        h = [(grid[0][0], 0, 0)]

        while h:
            t, r, c = heapq.heappop(h)
            if t > dist[r][c]:
                continue
            if r == n - 1 and c == n - 1:
                return t
            for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if 0 <= nr < n and 0 <= nc < n:
                    nt = max(t, grid[nr][nc])
                    if nt < dist[nr][nc]:
                        dist[nr][nc] = nt
                        heapq.heappush(h, (nt, nr, nc))
        return -1


# 解法三：二分水位上限 + BFS 连通性校验（思路最直观，时间 O(n^2 log n)，空间 O(n^2)）
class SolutionBinarySearch:
    def swimInWater(self, grid: List[List[int]]) -> int:
        n = len(grid)

        def can_reach(limit: int) -> bool:
            if grid[0][0] > limit:
                return False
            q = deque([(0, 0)])
            vis = [[False] * n for _ in range(n)]
            vis[0][0] = True
            while q:
                r, c = q.popleft()
                if r == n - 1 and c == n - 1:
                    return True
                for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                    if 0 <= nr < n and 0 <= nc < n and not vis[nr][nc] and grid[nr][nc] <= limit:
                        vis[nr][nc] = True
                        q.append((nr, nc))
            return False

        lo, hi = max(grid[0][0], grid[-1][-1]), n * n - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if can_reach(mid):
                hi = mid
            else:
                lo = mid + 1
        return lo
