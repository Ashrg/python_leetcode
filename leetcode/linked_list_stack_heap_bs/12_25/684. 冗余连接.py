"""
684. 冗余连接
中等
树可以看成是一个连通且 无环 的 无向 图。

给定往一棵 n 个节点 (节点值 1～n) 的树中添加一条边后的图。添加的边的两个顶点包含在 1 到 n 中间，且这条附加的边不属于树中已存在的边。图的信息记录于长度为 n 的二维数组 edges ，edges[i] = [ai, bi] 表示图中在 ai 和 bi 之间存在一条边。

请找出一条可以删去的边，删除后可使得剩余部分是一个有着 n 个节点的树。如果有多个答案，则返回数组 edges 中最后出现的那个。

示例 1：
输入: edges = [[1,2], [1,3], [2,3]]
输出: [2,3]

示例 2：
输入: edges = [[1,2], [2,3], [3,4], [1,4], [1,5]]
输出: [1,4]

提示:
n == edges.length
3 <= n <= 1000
edges[i].length == 2
1 <= ai < bi <= edges.length
ai != bi
edges 中无重复元素
给定的图是连通的
"""

from collections import deque
from typing import List


# 解法一：并查集判环（路径压缩 + 按大小合并，时间 O(n α(n))，空间 O(n)，标准模板）
class Solution:
    def findRedundantConnection(self, edges: List[List[int]]) -> List[int]:
        n = len(edges)
        parent = list(range(n + 1))
        size = [1] * (n + 1)

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]  # 路径减半压缩
                x = parent[x]
            return x

        for u, v in edges:
            ru, rv = find(u), find(v)
            # 两端点已连通，再加此边必成环，且是环上最后出现的边
            if ru == rv:
                return [u, v]
            if size[ru] < size[rv]:
                ru, rv = rv, ru
            parent[rv] = ru
            size[ru] += size[rv]
        return []


# 解法二：无向图拓扑剥叶找环（不断剥掉度为 1 的叶子，剩余节点即唯一环，时间 O(n)，空间 O(n)）
class SolutionTopo:
    def findRedundantConnection(self, edges: List[List[int]]) -> List[int]:
        n = len(edges)
        adj = [[] for _ in range(n + 1)]
        deg = [0] * (n + 1)
        for u, v in edges:
            adj[u].append(v)
            adj[v].append(u)
            deg[u] += 1
            deg[v] += 1

        q = deque(i for i in range(1, n + 1) if deg[i] == 1)
        while q:
            u = q.popleft()
            deg[u] = 0
            for v in adj[u]:
                if deg[v] > 0:
                    deg[v] -= 1
                    if deg[v] == 1:
                        q.append(v)

        # 环上所有点此时度数均为 2，倒序找第一条两端均在环上的边
        for u, v in reversed(edges):
            if deg[u] > 1 and deg[v] > 1:
                return [u, v]
        return []
