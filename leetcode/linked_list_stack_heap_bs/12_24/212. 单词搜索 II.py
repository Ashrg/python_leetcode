"""
212. 单词搜索 II
困难
给定一个 m x n 二维字符网格 board 和一个单词（字符串）列表 words， 返回所有二维网格上的单词 。

单词必须按照字母顺序，通过 相邻的单元格 内的字母构成，其中“相邻”单元格是那些水平相邻或垂直相邻的单元格。同一个单元格内的字母在一个单词中不允许被重复使用。

示例 1：
输入：board = [["o","a","a","n"],["e","t","a","e"],["i","h","k","r"],["i","f","l","v"]], words = ["oath","pea","eat","rain"]
输出：["eat","oath"]

示例 2：
输入：board = [["a","b"],["c","d"]], words = ["abcb"]
输出：[]

提示：
m == board.length
n == board[i].length
1 <= m, n <= 12
board[i][j] 是一个小写英文字母
1 <= words.length <= 3 * 10^4
1 <= words[i].length <= 10
words[i] 由小写英文字母组成
words 中的所有字符串互不相同
"""

from collections import Counter
from typing import List


# 解法一：Trie + 网格 DFS 回溯 + 动态删空叶子剪枝（经典 Hard 最优模板）
class Solution:
    def findWords(self, board: List[List[str]], words: List[str]) -> List[str]:
        root = {}
        for w in words:
            node = root
            for ch in w:
                node = node.setdefault(ch, {})
            node["#"] = w

        m, n = len(board), len(board[0])
        ans = []

        def dfs(r: int, c: int, parent: dict) -> None:
            ch = board[r][c]
            cur = parent[ch]
            # 命中后移除 "#" 防止重复收集
            word = cur.pop("#", None)
            if word is not None:
                ans.append(word)

            board[r][c] = ""
            for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if 0 <= nr < m and 0 <= nc < n and board[nr][nc] in cur:
                    dfs(nr, nc, cur)
            board[r][c] = ch

            # 剪枝：若该分支下已无剩余单词，直接摘除整棵空子树
            if not cur:
                del parent[ch]

        for i in range(m):
            for j in range(n):
                if board[i][j] in root:
                    dfs(i, j, root)
        return ans


# 解法二：频次预过滤 + 计数型 Trie 剪枝（先过滤网格拼不出的词，再用子树剩余计数剪枝）
class SolutionPreFilter:
    def findWords(self, board: List[List[str]], words: List[str]) -> List[str]:
        board_cnt = Counter(ch for row in board for ch in row)
        root = {"cnt": 0}
        for w in words:
            # 网格里字符频次不够的词直接跳过，减少建树与搜索规模
            if any(c > board_cnt[ch] for ch, c in Counter(w).items()):
                continue
            node = root
            node["cnt"] += 1
            for ch in w:
                if ch not in node:
                    node[ch] = {"cnt": 0}
                node = node[ch]
                node["cnt"] += 1
            node["#"] = w

        m, n = len(board), len(board[0])
        ans = []

        def dfs(r: int, c: int, node: dict) -> int:
            ch = board[r][c]
            cur = node[ch]
            found = 0
            if "#" in cur:
                ans.append(cur.pop("#"))
                found += 1

            board[r][c] = ""
            if cur["cnt"] > found:
                for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                    if 0 <= nr < m and 0 <= nc < n:
                        nxt = board[nr][nc]
                        if nxt in cur and cur[nxt]["cnt"] > 0:
                            found += dfs(nr, nc, cur)
            board[r][c] = ch
            cur["cnt"] -= found
            return found

        for i in range(m):
            for j in range(n):
                if board[i][j] in root and root[board[i][j]]["cnt"] > 0:
                    dfs(i, j, root)
        return ans
