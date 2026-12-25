"""
990. 等式方程的可满足性
中等
给定一个由表示变量之间关系的字符串方程组成的数组，每个字符串方程 equations[i] 的长度为 4，并采用两种不同的形式之一："a==b" 或 "a!=b"。在这里，a 和 b 是小写字母（不一定不同），表示单字母变量名。

只有当可以将整数分配给变量名，以便满足所有给定的方程时才返回 true，否则返回 false。

示例 1：
输入：["a==b","b!=a"]
输出：false
解释：如果我们指定，a = 1 且 b = 1，那么可以满足第一个方程，但无法满足第二个方程。没有办法分配变量同时满足这两个方程。

示例 2：
输入：["b==a","a==b"]
输出：true
解释：我们可以指定 a = 1 且 b = 1 以满足满足这两个方程。

示例 3：
输入：["a==b","b==c","a==c"]
输出：true

示例 4：
输入：["a==b","b!=c","c==a"]
输出：false

示例 5：
输入：["c==c","b==d","x!=z"]
输出：true

提示：
1 <= equations.length <= 500
equations[i].length == 4
equations[i][0] 和 equations[i][3] 是小写字母
equations[i][1] 要么是 '='，要么是 '!'
equations[i][2] 是 '='
"""

from typing import List


# 解法一：并查集维护等价类（先合并所有 "=="，再校验所有 "!="，时间 O(n + Σ α(Σ))，空间 O(Σ)）
class Solution:
    def equationsPossible(self, equations: List[str]) -> bool:
        parent = list(range(26))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for eq in equations:
            if eq[1] == "=":
                a, b = ord(eq[0]) - 97, ord(eq[3]) - 97
                parent[find(a)] = find(b)

        for eq in equations:
            if eq[1] == "!":
                a, b = ord(eq[0]) - 97, ord(eq[3]) - 97
                if find(a) == find(b):
                    return False
        return True


# 解法二：无向图连通块染色 DFS（用 "==" 建图并对每个连通分量编号，再校验 "!="，时间 O(n + Σ)）
class SolutionDFS:
    def equationsPossible(self, equations: List[str]) -> bool:
        adj = [[] for _ in range(26)]
        for eq in equations:
            if eq[1] == "=":
                a, b = ord(eq[0]) - 97, ord(eq[3]) - 97
                adj[a].append(b)
                adj[b].append(a)

        color = [-1] * 26
        cid = 0
        for i in range(26):
            if color[i] == -1:
                stack = [i]
                color[i] = cid
                while stack:
                    u = stack.pop()
                    for v in adj[u]:
                        if color[v] == -1:
                            color[v] = cid
                            stack.append(v)
                cid += 1

        for eq in equations:
            if eq[1] == "!":
                a, b = ord(eq[0]) - 97, ord(eq[3]) - 97
                if color[a] == color[b]:
                    return False
        return True
