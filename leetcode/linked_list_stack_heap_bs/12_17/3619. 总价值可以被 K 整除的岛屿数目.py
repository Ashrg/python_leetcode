""" 
3619. 总价值可以被 K 整除的岛屿数目
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个 m x n 的矩阵 grid 和一个正整数 k。一个 岛屿 是由 正 整数（表示陆地）组成的，并且陆地间 四周 连通（水平或垂直）。

一个岛屿的总价值是该岛屿中所有单元格的值之和。

返回总价值可以被 k 整除 的岛屿数量。

 
"""
#变种题速刷 电风扇过程加上对数据的处理即可
class Solution:
    def countIslands(self, grid: list[list[int]], k: int) -> int:
        if not grid or not grid[0]:
            return 0

        m, n = len(grid), len(grid[0])
        count = 0

        def dfs(r: int, c: int) -> int:
            # 越界或不是陆地（值为 0），贡献为 0
            if r < 0 or r >= m or c < 0 or c >= n or grid[r][c] == 0:
                return 0

            # 先保存当前格子的价值，再沉岛避免重复访问
            total = grid[r][c]
            grid[r][c] = 0

            # 累加四个方向的价值
            total += dfs(r + 1, c)
            total += dfs(r - 1, c)
            total += dfs(r, c + 1)
            total += dfs(r, c - 1)
            return total

        for i in range(m):
            for j in range(n):
                if grid[i][j] > 0 and dfs(i, j) % k == 0:
                    count += 1

        return count