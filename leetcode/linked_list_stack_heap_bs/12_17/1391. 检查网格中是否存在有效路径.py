""" 
1391. 检查网格中是否存在有效路径

给你一个 m x n 的网格 grid。网格里的每个单元都代表一条街道。grid[i][j] 的街道可以是：

1 表示连接左单元格和右单元格的街道。
2 表示连接上单元格和下单元格的街道。
3 表示连接左单元格和下单元格的街道。
4 表示连接右单元格和下单元格的街道。
5 表示连接左单元格和上单元格的街道。
6 表示连接右单元格和上单元格的街道。
"""
#依然dfs  至少改变每个数字后面能探索的方向
class Solution:
    def hasValidPath(self, grid: list[list[int]]) -> bool:
        m, n = len(grid), len(grid[0])

        # 每种街道对应的两个连通方向 (dr, dc)
        dirs = {
            1: ((0, -1), (0, 1)),  # 左、右
            2: ((-1, 0), (1, 0)),  # 上、下
            3: ((0, -1), (1, 0)),  # 左、下
            4: ((0, 1), (1, 0)),  # 右、下
            5: ((0, -1), (-1, 0)),  # 左、上
            6: ((0, 1), (-1, 0)),  # 右、上
        }

        def dfs(r: int, c: int) -> bool:
            # 到达终点
            if r == m - 1 and c == n - 1:
                return True

            # 先保存街道类型，再置 0 标记已访问
            street = grid[r][c]
            grid[r][c] = 0

            for dr, dc in dirs[street]:
                nr, nc = r + dr, c + dc
                # 1. 不越界  2. 邻居未访问  3. 邻居能从反方向 (-dr, -dc) 接回来
                if (
                    0 <= nr < m
                    and 0 <= nc < n
                    and grid[nr][nc] != 0
                    and (-dr, -dc) in dirs[grid[nr][nc]]
                ) and dfs(nr, nc):
                    return True
            return False

        return dfs(0, 0)