""" 
1292. 元素和小于等于阈值的正方形的最大边长

给你一个大小为 m x n 的矩阵 mat 和一个整数阈值 threshold。

请你返回元素总和小于或等于阈值的正方形区域的最大边长；如果没有这样的正方形区域，则返回 0 。
 

示例 1：



输入：mat = [[1,1,3,2,4,3,2],[1,1,3,2,4,3,2],[1,1,3,2,4,3,2]], threshold = 4
输出：2
解释：总和小于或等于 4 的正方形的最大边长为 2，如图所示。
示例 2：

输入：mat = [[2,2,2,2,2],[2,2,2,2,2],[2,2,2,2,2],[2,2,2,2,2],[2,2,2,2,2]], threshold = 1
输出：0
 

提示：

m == mat.length
n == mat[i].length
1 <= m, n <= 300
0 <= mat[i][j] <= 104
0 <= threshold <= 105 
"""
#暴力 从大到小用一个正方形去框 到能成立为止
class Solution:
    def maxSideLength(self, mat: list[list[int]], threshold: int) -> int:
        m, n = len(mat), len(mat[0])
        l = min(m,n)
        s = [[0] * (n + 1) for _ in range(m + 1)]
        for i, row in enumerate(mat):
            for j, x in enumerate(row):
                s[i + 1][j + 1] = s[i + 1][j] + s[i][j + 1] - s[i][j] + x
                
        for k in range(l,-1,-1):
            for i in range(m - k + 1):
                for j in range(n - k + 1):
                    area = s[i+k][j+k] - s[i][j + k] - s[i + k ][j ] + s[i][j]
                    
                    if area <= threshold:
                        return k

        return 0 
    
#用二分答案查找

class SolutionBinarySearch:
    def maxSideLength(self, mat: list[list[int]], threshold: int) -> int:
        m, n = len(mat), len(mat[0])
        s = [[0] * (n + 1) for _ in range(m + 1)]
        for i, row in enumerate(mat):
            for j, x in enumerate(row):
                s[i + 1][j + 1] = s[i + 1][j] + s[i][j + 1] - s[i][j] + x

        def query(r1: int, c1: int, r2: int, c2: int) -> int:
            return s[r2 + 1][c2 + 1] - s[r2 + 1][c1] - s[r1][c2 + 1] + s[r1][c1]

        def check(k: int) -> bool:
            for i in range(m - k + 1):
                for j in range(n - k + 1):
                    if query(i, j, i + k - 1, j + k - 1) <= threshold:
                        return True
            return False

        # 二分查找最大合法边长（闭区间 [0, min(m, n)]）
        lo, hi = 0, min(m, n)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if check(mid):
                lo = mid
            else:
                hi = mid - 1
        return lo


#设当前已找到的最大边长为 `ans`。按行、列顺序枚举正方形的右下角 (i, j)，我们只需要看边长为 k = ans + 1 的正方形是否合法
class SolutionOptimal:
    def maxSideLength(self, mat: list[list[int]], threshold: int) -> int:
        m, n = len(mat), len(mat[0])
        s = [[0] * (n + 1) for _ in range(m + 1)]
        ans = 0
        for i, row in enumerate(mat):
            for j, x in enumerate(row):
                s[i + 1][j + 1] = s[i + 1][j] + s[i][j + 1] - s[i][j] + x
                # 尝试以 (i, j) 为右下角，扩展边长到 k = ans + 1
                k = ans + 1
                if i + 1 >= k and j + 1 >= k:
                    r1, c1 = i + 1 - k, j + 1 - k
                    square_sum = s[i + 1][j + 1] - s[i + 1][c1] - s[r1][j + 1] + s[r1][c1]
                    if square_sum <= threshold:
                        ans += 1
        return ans
    

#二分答案 + 行列分离滑动窗口
class SolutionSlidingWindowBS:
    def maxSideLength(self, mat: list[list[int]], threshold: int) -> int:
        m, n = len(mat), len(mat[0])

        def check(k: int) -> bool:
            if k == 0:
                return True
            cols = n - k + 1
            # 1. 每行长度 k 的滑窗和
            row_win = [[0] * cols for _ in range(m)]
            for i in range(m):
                w = sum(mat[i][:k])
                row_win[i][0] = w
                for j in range(1, cols):
                    w += mat[i][j + k - 1] - mat[i][j - 1]
                    row_win[i][j] = w
            # 2. 每列长度 k 的滑窗和
            for j in range(cols):
                w = sum(row_win[i][j] for i in range(k))
                if w <= threshold:
                    return True
                for i in range(1, m - k + 1):
                    w += row_win[i + k - 1][j] - row_win[i - 1][j]
                    if w <= threshold:
                        return True
            return False

        lo, hi = 0, min(m, n)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if check(mid):
                lo = mid
            else:
                hi = mid - 1
        return lo