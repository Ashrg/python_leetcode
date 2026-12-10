""" 
3070. 元素和小于等于 k 的子矩阵的数目
中等
相关标签
premium lock icon
相关企业
给你一个下标从 0 开始的整数矩阵 grid 和一个整数 k。

返回包含 grid 左上角元素、元素和小于或等于 k 的 子矩阵的数目。

 

示例 1：


输入：grid = [[7,6,3],[6,6,1]], k = 18
输出：4
解释：如上图所示，只有 4 个子矩阵满足：包含 grid 的左上角元素，并且元素和小于或等于 18 

m == grid.length 
n == grid[i].length
1 <= n, m <= 1000 
0 <= grid[i][j] <= 1000
1 <= k <= 109
"""

class Solution:
    def countSubmatrices(self, grid: list[list[int]], k: int) -> int:
        m, n = len(grid), len(grid[0])

        if grid[0][0] > k:
            return 0
        
        s = [[0]* (n + 1) for _ in range(m + 1)]
        ans = 0
        for i,row in enumerate(grid):
            for j, x in enumerate(row):
                s[i + 1][j + 1] = s[i+1][j] + s[i][j+ 1] - s[i][j] + x
                if s[i + 1][j + 1] <= k:
                    ans += 1
                else:
                    continue
        
        return ans

#由于 元素都非负 可以考虑剪枝的思想 本题要求的就是[i,j]范围内的 子矩阵值 考虑到对于固定的行数 相当于求每列从左向右值的累加 O(mn) 
class Solution:
    def countSubmatrices(self, grid: list[list[int]], k: int) -> int:
        n = len(grid), len(grid[0])
        
        col_sum = [0]*n
        ans = 0
        
        for row in grid:
            cur = 0
            for j, x in enumerate(row):
                col_sum[j] += x
                cur += col_sum[j]
                if cur > k:
                    break
                ans += 1
        
        return ans