"""
785. 判断二分图
中等
存在一个 无向图 ，图中有 n 个节点。其中每个节点都有一个介于 0 到 n - 1 之间的唯一编号。给你一个二维数组 graph ，其中 graph[u] 是一个节点数组，由节点 u 的邻接节点组成。形式上，对于 graph[u] 中的每个 v ，都存在一条位于节点 u 和节点 v 之间的无向边。该无向图同时具有以下属性：
- 不存在自环（graph[u] 不包含 u）。
- 不存在平行边（graph[u] 不包含重复值）。
- 如果 v 在 graph[u] 内，那么 u 也应该在 graph[v] 内（该图是无向图）
- 这个图可能不是连通图，也就是说两个节点 u 和 v 之间可能不存在一条连通彼此的路径。

二分图 定义：如果能将一个图的节点集合分割成两个独立的子集 A 和 B ，并使图中的每一条边的两个节点一个来自 A 集合，一个来自 B 集合，就将这个图称为 二分图 。

如果图是二分图，返回 true ；否则，返回 false 。

示例 1：
输入：graph = [[1,2,3],[0,2],[0,1,3],[0,2]]
输出：false

示例 2：
输入：graph = [[1,3],[0,2],[1,3],[0,2]]
输出：true

提示：
graph.length == n
1 <= n <= 100
0 <= graph[u].length < n
0 <= graph[u][i] <= n - 1
graph[u] 不会包含 u
graph[u] 的所有值 互不相同
如果 graph[u] 包含 v，那么 graph[v] 也会包含 u
"""

from collections import deque
from typing import List


# 解法一：BFS 二染色（遍历所有连通分量，邻接点染反色，冲突即非二分图，时间 O(V + E)，空间 O(V)）
class Solution:
    def isBipartite(self, graph: List[List[int]]) -> bool:
        n = len(graph)
        color = [0] * n  # 0 未染色，1 / -1 两种颜色

        for start in range(n):
            if color[start] != 0:
                continue
            color[start] = 1
            q = deque([start])
            while q:
                u = q.popleft()
                for v in graph[u]:
                    if color[v] == 0:
                        color[v] = -color[u]
                        q.append(v)
                    elif color[v] == color[u]:
                        return False
        return True


# 解法二：并查集（u 的所有邻居必在同一集合，且不能与 u 同集合，时间 O((V + E) α(V))）
class SolutionDSU:
    def isBipartite(self, graph: List[List[int]]) -> bool:
        n = len(graph)
        parent = list(range(n))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for u, nbrs in enumerate(graph):
            if not nbrs:
                continue
            ru = find(u)
            first = find(nbrs[0])
            if ru == first:
                return False
            for v in nbrs[1:]:
                rv = find(v)
                if ru == rv:
                    return False
                parent[rv] = first
        return True
