""" 
1314. 矩阵区域和

提示
给你一个 m x n 的矩阵 mat 和一个整数 k ，请你返回一个矩阵 answer ，其中每个 answer[i][j] 是所有满足下述条件的元素 mat[r][c] 的和： 

i - k <= r <= i + k, 
j - k <= c <= j + k 且
(r, c) 在矩阵内。
 

示例 1：

输入：mat = [[1,2,3],[4,5,6],[7,8,9]], k = 1
输出：[[12,21,16],[27,45,33],[24,39,28]]
示例 2：

输入：mat = [[1,2,3],[4,5,6],[7,8,9]], k = 2
输出：[[45,45,45],[45,45,45],[45,45,45]]
 

提示：

m == mat.length
n == mat[i].length
1 <= m, n, k <= 100
1 <= mat[i][j] <= 100

"""
#实际是相当于一个扩展矩阵[i-k,i+k][j-k,j+k]的值 但是实际处理不用真的扩展（下标一一对应很复杂）直接把边界用判断语句去除即可
class Solution:
    def matrixBlockSum(self, mat: list[list[int]], k: int) -> list[list[int]]:
        r, c = len(mat), len(mat[0])

        s = [[0]* (c + 1) for _ in range(r + 1)]

        for i, row in enumerate(mat):
            for j, x in enumerate(row):
                s[i + 1][j + 1] = s[i + 1][j] + s[i][j + 1] - s[i][j] + x
        
        ans = [[0]* c for _ in range(r)]

        for i in range(r):
            for j in range(c):
                r1,c1 = max(0,i-k), max(0,j-k)
                r2,c2 = min(r - 1,i+k), min(c - 1,j+k)
                ans[i][j] = s[r2+1][c2+1] - s[r1][c2+1] - s[r2+1][c1] +          s[r1][c1]

        return ans
    
    
#另一种写法 行列分离滑动窗口（Separable Box Filter） 把需要对全局求和的问题转化为局部求和的问题 复杂度一致的情况下进行的运算次数少
class Solution:
    def matrixBlockSum(self, mat: list[list[int]], k: int) -> list[list[int]]:
        m, n = len(mat), len(mat[0])
        ans = [[0] * n for _ in range(m)]
        
        # 1. 横向滑动窗口：计算每行半径为 k 的局部和，直接存入 ans
        for i in range(m):
            window_sum = sum(mat[i][:min(n, k + 1)])
            for j in range(n):
                ans[i][j] = window_sum
                if j + k + 1 < n:
                    window_sum += mat[i][j + k + 1]
                if j - k >= 0:
                    window_sum -= mat[i][j - k]
                    
        # 2. 纵向滑动窗口：逐列计算半径为 k 的局部和并覆写 ans
        for j in range(n):
            col = [ans[i][j] for i in range(m)]  # 仅需 O(m) 临时缓冲防止覆盖未读数据
            window_sum = sum(col[:min(m, k + 1)])
            for i in range(m):
                ans[i][j] = window_sum
                if i + k + 1 < m:
                    window_sum += col[i + k + 1]
                if i - k >= 0:
                    window_sum -= col[i - k]
                    
        return ans