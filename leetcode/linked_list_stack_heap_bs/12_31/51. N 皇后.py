"""
51. N 皇后
困难
按照国际象棋的规则，皇后可以攻击与之处在同一行或同一斜线上的棋子。

n 皇后问题 研究的是如何将 n 个皇后放置在 n×n 的棋盘上，并且使皇后彼此之间不能相互攻击。

给你一个整数 n ，返回所有不同的 n 皇后问题 的解决方案。

每一种解法包含一个不同的 n 皇后问题 的棋子放置方案，该方案中 'Q' 和 '.' 分别代表了皇后和空位。

示例 1：
输入：n = 4
输出：[[".Q..","...Q","Q...","..Q."],["..Q.","Q...","...Q",".Q.."]]
解释：如上图所示，4 皇后问题存在两个不同的解法。

示例 2：
输入：n = 1
输出：[["Q"]]

提示：
1 <= n <= 9
"""

from typing import List


# 解法一：位运算状态压缩回溯（O(1) 判列/双对角线冲突 + lowbit 仅枚举合法列，最快）
class Solution:
    def solveNQueens(self, n: int) -> List[List[str]]:
        full = (1 << n) - 1
        queens = [0] * n
        ans = []

        def dfs(r: int, cols: int, diag1: int, diag2: int) -> None:
            if r == n:
                ans.append(["." * c + "Q" + "." * (n - c - 1) for c in queens])
                return
            avail = full & ~(cols | diag1 | diag2)
            while avail:
                bit = avail & -avail
                avail ^= bit
                c = bit.bit_length() - 1
                queens[r] = c
                dfs(r + 1, cols | bit, (diag1 | bit) << 1, (diag2 | bit) >> 1)

        dfs(0, 0, 0, 0)
        return ans


# 解法二：布尔数组标记列与对角线（面试手写最直观清晰，不易出错）
class SolutionArray:
    def solveNQueens(self, n: int) -> List[List[str]]:
        col = [False] * n
        diag1 = [False] * (2 * n - 1)  # r + c
        diag2 = [False] * (2 * n - 1)  # r - c + (n - 1)
        queens = [0] * n
        ans = []

        def dfs(r: int) -> None:
            if r == n:
                ans.append(["." * c + "Q" + "." * (n - c - 1) for c in queens])
                return
            for c in range(n):
                d1, d2 = r + c, r - c + n - 1
                if col[c] or diag1[d1] or diag2[d2]:
                    continue
                col[c] = diag1[d1] = diag2[d2] = True
                queens[r] = c
                dfs(r + 1)
                col[c] = diag1[d1] = diag2[d2] = False

        dfs(0)
        return ans
