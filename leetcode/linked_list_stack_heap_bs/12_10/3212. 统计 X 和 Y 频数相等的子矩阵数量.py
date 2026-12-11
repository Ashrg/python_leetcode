""" 
3212. 统计 X 和 Y 频数相等的子矩阵数量

给你一个二维字符矩阵 grid，其中 grid[i][j] 可能是 'X'、'Y' 或 '.'，返回满足以下条件的子矩阵数量：

包含 grid[0][0]
'X' 和 'Y' 的频数相等。
至少包含一个 'X'。
 

示例 1：

输入： grid = [["X","Y","."],["Y",".","."]]

输出： 3

解释：
"""
#分别求所有的x和y的数量和 暴力
class Solution:
    def numberOfSubmatrices(self, grid: list[list[str]]) -> int:
        m, n = len(grid), len(grid[0])
        s_x = [[0]*(n+1) for _ in range (m+1)]
        s_y = [[0]*(n+1) for _ in range (m+1)]
        ans = 0
        for i,row in enumerate(grid):
            for j, x in enumerate(row):
                s_x[i + 1][j + 1] = s_x[i + 1][j] + s_x[i][j + 1] - s_x[i][j]  + (1 if x == "X" else 0)
                s_y[i + 1][j + 1] = s_y[i + 1][j] + s_y[i][j + 1] - s_y[i][j]  + (1 if x == "Y" else 0)
                if s_x[i+1][j+1] > 0 and s_x[i+1][j+1] == s_y[i+1][j+1]:
                    ans += 1
        
        return ans
    
#优化 与前几题类似 换成一维列计数 + 行内累加  
class Solution1D:
    def numberOfSubmatrices(self, grid: list[list[str]]) -> int:
        n = len(grid[0])
        col_x = [0] * n
        col_y = [0] * n
        ans = 0
        for row in grid:
            rx = ry = 0
            for j, ch in enumerate(row):
                if ch == "X":
                    col_x[j] += 1
                elif ch == "Y":
                    col_y[j] += 1
                rx += col_x[j]
                ry += col_y[j]
                if rx > 0 and rx == ry:
                    ans += 1
        return ans