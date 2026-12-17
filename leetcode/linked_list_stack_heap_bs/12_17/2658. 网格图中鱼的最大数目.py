""" 
2658. 网格图中鱼的最大数目
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个下标从 0 开始大小为 m x n 的二维整数数组 grid ，其中下标在 (r, c) 处的整数表示：

如果 grid[r][c] = 0 ，那么它是一块 陆地 。
如果 grid[r][c] > 0 ，那么它是一块 水域 ，且包含 grid[r][c] 条鱼。
一位渔夫可以从任意 水域 格子 (r, c) 出发，然后执行以下操作任意次：

捕捞格子 (r, c) 处所有的鱼，或者
移动到相邻的 水域 格子。
请你返回渔夫最优策略下， 最多 可以捕捞多少条鱼。如果没有水域格子，请你返回 0 。

格子 (r, c) 相邻 的格子为 (r, c + 1) ，(r, c - 1) ，(r + 1, c) 和 (r - 1, c) ，前提是相邻格子在网格图内。

 


"""
#同样是变种 陆地和水地位反转
class Solution:
    def findMaxFish(self, grid: list[list[int]]) -> int:
        if not grid or not grid[0]:
            return 0

        m, n = len(grid), len(grid[0])
        ans = 0

        def dfs(r: int, c: int) -> int:
            # 越界或遇到陆地（值为 0），贡献为 0
            if r < 0 or r >= m or c < 0 or c >= n or grid[r][c] == 0:
                return 0

            # 先记录鱼的数量，再将当前水域置 0（表示已捕捞）
            total = grid[r][c]
            grid[r][c] = 0

            # 累加四个方向能捕到的鱼
            total += dfs(r + 1, c)
            total += dfs(r - 1, c)
            total += dfs(r, c + 1)
            total += dfs(r, c - 1)
            return total

        for i in range(m):
            for j in range(n):
                if grid[i][j] > 0:
                    ans = max(ans, dfs(i, j))

        return ans