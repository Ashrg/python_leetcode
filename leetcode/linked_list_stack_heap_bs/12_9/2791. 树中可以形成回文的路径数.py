""" 
2791. 树中可以形成回文的路径数

提示
给你一棵 树（即，一个连通、无向且无环的图），根 节点为 0 ，由编号从 0 到 n - 1 的 n 个节点组成。这棵树用一个长度为 n 、下标从 0 开始的数组 parent 表示，其中 parent[i] 为节点 i 的父节点，由于节点 0 为根节点，所以 parent[0] == -1 。

另给你一个长度为 n 的字符串 s ，其中 s[i] 是分配给 i 和 parent[i] 之间的边的字符。s[0] 可以忽略。

找出满足 u < v ，且从 u 到 v 的路径上分配的字符可以 重新排列 形成 回文 的所有节点对 (u, v) ，并返回节点对的数目。

如果一个字符串正着读和反着读都相同，那么这个字符串就是一个 回文 。

 

示例 1：



输入：parent = [-1,0,0,1,1,2], s = "acaabc"
输出：8
解释：符合题目要求的节点对分别是：
- (0,1)、(0,2)、(1,3)、(1,4) 和 (2,5) ，路径上只有一个字符，满足回文定义。
- (2,3)，路径上字符形成的字符串是 "aca" ，满足回文定义。
- (1,5)，路径上字符形成的字符串是 "cac" ，满足回文定义。
- (3,5)，路径上字符形成的字符串是 "acac" ，可以重排形成回文 "acca" 。

"""
from collections import Counter
#由于从根到 LCA(u, v) 的公共部分在异或中会自相抵消（$x \oplus x = 0$），因此任意两点 $(u, v)$ 简单路径的异或和直接等于 xor[u] ^ xor[v]。
class Solution:
    def countPalindromePaths(self, parent: list[int], s: str) -> int:
        n = len(parent)
        g = [[] for _ in range(n)]
        for i in range(1, n):
            g[parent[i]].append((i, 1 << (ord(s[i]) - ord('a'))))
        
        cnt = Counter()
        ans = 0
        
        def dfs(u: int, mask: int) -> None:
            nonlocal ans
            ans += cnt[mask]
            for d in range(26):
                ans += cnt[mask ^ (1 << d)]
            cnt[mask] += 1
            for v, w in g[u]:
                dfs(v, mask ^ w)
        
        dfs(0, 0)
        return ans