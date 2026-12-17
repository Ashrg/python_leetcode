""" 
面试题 16.19. 水域大小

提示
你有一个用于表示一片土地的整数矩阵land，该矩阵中每个点的值代表对应地点的海拔高度。若值为0则表示水域。由垂直、水平或对角连接的水域为池塘。池塘的大小是指相连接的水域的个数。编写一个方法来计算矩阵中所有池塘的大小，返回值需要从小到大排序。

示例：

输入：
[
  [0,2,1,0],
  [0,1,0,1],
  [1,1,0,1],
  [0,1,0,1]
]
输出： [1,2,4]

"""

class Solution:
    def pondSizes(self, land: list[list[int]]) -> list[int]:
        if not land or not land[0]:
            return []

        m, n = len(land), len(land[0])
        res = []

        def dfs(r: int, c: int) -> int:
            # 越界或不是水域（值不为 0），贡献为 0
            if r < 0 or r >= m or c < 0 or c >= n or land[r][c] != 0:
                return 0

            # 先标记为已访问（改成非 0 值）
            land[r][c] = -1
            area = 1

            # 遍历周围 3x3 的所有格子（包括自身）
            for nr in range(r - 1, r + 2):
                for nc in range(c - 1, c + 2):
                    area += dfs(nr, nc)
            return area

        for i in range(m):
            for j in range(n):
                if land[i][j] == 0:
                    res.append(dfs(i, j))

        res.sort()
        return res

#写法变种 熟悉python写法
def pondSizes(self, land: list[list[int]]) -> list[int]:
        if not land or not land[0]:
            return []

        m, n = len(land), len(land[0])
        res = []

        # 八个方向：水平、垂直、对角
        dirs = (
            (-1, -1),
            (-1, 0),
            (-1, 1),
            (0, -1),
            (0, 1),
            (1, -1),
            (1, 0),
            (1, 1),
        )

        def dfs(r: int, c: int) -> int:
            # 越界或不是水域（值不为 0），贡献为 0
            if r < 0 or r >= m or c < 0 or c >= n or land[r][c] != 0:
                return 0

            # 标记为已访问（改成非 0 值，如 -1）
            land[r][c] = -1
            area = 1

            for dr, dc in dirs:
                area += dfs(r + dr, c + dc)
            return area

        for i in range(m):
            for j in range(n):
                if land[i][j] == 0:
                    res.append(dfs(i, j))

        res.sort()
        return res