"""
399. 除法求值
中等
给你一个变量对数组 equations 和一个实数值数组 values 作为已知条件，其中 equations[i] = [Ai, Bi] 和 values[i] 共同表示等式 Ai / Bi = values[i] 。每个 Ai 或 Bi 是一个表示单个变量的字符串。

另有一些以数组 queries 表示的问题，其中 queries[j] = [Cj, Dj] 表示第 j 个问题，请你根据已知条件找出 Cj / Dj = ? 的结果作为答案。

返回 所有问题的答案 。如果存在某个无法确定的答案，则用 -1.0 替代这个答案。如果问题中出现了给定的已知条件中没有出现的字符串，也需要用 -1.0 替代这个答案。

注意：输入总是有效的。你可以假设除法运算中不会出现除数为 0 的情况，且不存在任何矛盾的结果。
注意：未在等式列表中出现的变量是未定义的，因此无法确定它们的答案。

示例 1：
输入：equations = [["a","b"],["b","c"]], values = [2.0,3.0], queries = [["a","c"],["b","a"],["a","e"],["a","a"],["x","x"]]
输出：[6.00000,0.50000,-1.00000,1.00000,-1.00000]

示例 2：
输入：equations = [["a","b"],["b","c"],["bc","cd"]], values = [1.5,2.5,5.0], queries = [["a","c"],["c","b"],["bc","cd"],["cd","bc"]]
输出：[3.75000,0.40000,5.00000,0.20000]

示例 3：
输入：equations = [["a","b"]], values = [0.5], queries = [["a","b"],["b","a"],["a","c"],["x","y"]]
输出：[0.50000,2.00000,-1.00000,-1.00000]

提示：
1 <= equations.length <= 20
equations[i].length == 2
1 <= Ai.length, Bi.length <= 5
values.length == equations.length
0.0 < values[i] <= 20.0
1 <= queries.length <= 20
queries[i].length == 2
1 <= Cj.length, Dj.length <= 5
Ai, Bi, Cj, Dj 由小写英文字母与数字组成
"""

from collections import defaultdict, deque
from typing import List


# 解法一：带权并查集（维护 weight[x] = x / parent[x]，支持海量在线查询，时间 O((E + Q) α(V))）
class Solution:
    def calcEquation(
        self, equations: List[List[str]], values: List[float], queries: List[List[str]]
    ) -> List[float]:
        parent = {}
        weight = {}  # weight[x] = val(x) / val(parent[x])

        def find(x: str) -> str:
            if parent[x] != x:
                orig_p = parent[x]
                parent[x] = find(orig_p)
                weight[x] *= weight[orig_p]  # 路径压缩时累乘到根的比值
            return parent[x]

        for (a, b), v in zip(equations, values):
            if a not in parent:
                parent[a] = a
                weight[a] = 1.0
            if b not in parent:
                parent[b] = b
                weight[b] = 1.0
            ra, rb = find(a), find(b)
            if ra != rb:
                # val(a)/val(b) = v => (w[a]*ra)/(w[b]*rb) = v => ra/rb = v * w[b] / w[a]
                parent[ra] = rb
                weight[ra] = v * weight[b] / weight[a]

        ans = []
        for a, b in queries:
            if a not in parent or b not in parent:
                ans.append(-1.0)
            else:
                ra, rb = find(a), find(b)
                ans.append(weight[a] / weight[b] if ra == rb else -1.0)
        return ans


# 解法二：双向带权图 + BFS 寻路（直觉最清晰，每次查询时间 O(V + E)）
class SolutionBFS:
    def calcEquation(
        self, equations: List[List[str]], values: List[float], queries: List[List[str]]
    ) -> List[float]:
        graph = defaultdict(list)
        for (a, b), v in zip(equations, values):
            graph[a].append((b, v))
            graph[b].append((a, 1.0 / v))

        def bfs(src: str, dst: str) -> float:
            if src not in graph or dst not in graph:
                return -1.0
            if src == dst:
                return 1.0
            q = deque([(src, 1.0)])
            visited = {src}
            while q:
                u, prod = q.popleft()
                for v, w in graph[u]:
                    if v == dst:
                        return prod * w
                    if v not in visited:
                        visited.add(v)
                        q.append((v, prod * w))
            return -1.0

        return [bfs(a, b) for a, b in queries]


# 解法三：Floyd-Warshall 全源传递闭包（节点数极少且查询极多时，预处理 O(V^3)，查询 O(1)）
class SolutionFloyd:
    def calcEquation(
        self, equations: List[List[str]], values: List[float], queries: List[List[str]]
    ) -> List[float]:
        dist = defaultdict(dict)
        for (a, b), v in zip(equations, values):
            dist[a][a] = 1.0
            dist[b][b] = 1.0
            dist[a][b] = v
            dist[b][a] = 1.0 / v

        nodes = list(dist.keys())
        for k in nodes:
            for i in dist[k]:
                for j in dist[k]:
                    if j not in dist[i]:
                        dist[i][j] = dist[i][k] * dist[k][j]

        return [dist[a].get(b, -1.0) if a in dist else -1.0 for a, b in queries]
