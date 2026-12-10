""" 
1738. 找出第 K 大的异或坐标值

给你一个二维矩阵 matrix 和一个整数 k ，矩阵大小为 m x n 由非负整数组成。

矩阵中坐标 (a, b) 的 目标值 可以通过对所有元素 matrix[i][j] 执行异或运算得到，其中 i 和 j 满足 0 <= i <= a < m 且 0 <= j <= b < n（下标从 0 开始计数）。

请你找出 matrix 的所有坐标中第 k 大的目标值（k 的值从 1 开始计数）。

 

示例 1：

输入：matrix = [[5,2],[1,6]], k = 1
输出：7
解释：坐标 (0,1) 的目标值是 5 XOR 2 = 7 ，为最大的目标值。
示例 2：

输入：matrix = [[5,2],[1,6]], k = 2
输出：5
解释：坐标 (0,0) 的目标值是 5 = 5 ，为第 2 大的目标值。
示例 3：

输入：matrix = [[5,2],[1,6]], k = 3
输出：4
解释：坐标 (1,0) 的目标值是 5 XOR 1 = 4 ，为第 3 大的目标值。
示例 4：

输入：matrix = [[5,2],[1,6]], k = 4
输出：0
解释：坐标 (1,1) 的目标值是 5 XOR 2 XOR 1 XOR 6 = 0 ，为第 4 大的目标值。
 

提示：

m == matrix.length
n == matrix[i].length
1 <= m, n <= 1000
0 <= matrix[i][j] <= 106
1 <= k <= m * n
"""
#异或的迭代方式是 s[i+1][j+1] = s[i+1][j]^s[i][j+1]^s[i][j]^x 注意到这点就是正常的二维前缀和计算 加一个排序求值
class Solution:
    def kthLargestValue(self, matrix: list[list[int]], k: int) -> int:
        m,n =len(matrix),len(matrix[0])
        s = [[0]*(n+1) for _ in range(m + 1)]
        vals = []
        for i,row in enumerate(matrix):
            for j, x in enumerate(row):
                s[i+1][j+1] = s[i+1][j]^s[i][j+1]^s[i][j]^x
                vals.append(s[i+1][j+1])
        vals.sort()
        return s[-k]

#优化1:参照3070思路 用一维滑动窗口异或 加上剪枝(维护最小堆)
import heapq
class SolutionHeap:
    def kthLargestValue(self, matrix: list[list[int]], k: int) -> int:
        n = len(matrix[0])
        col_xor = [0] * n
        heap = []  # 最小堆，维护最大的 k 个元素
        for row in matrix:
            cur = 0
            for j, x in enumerate(row):
                col_xor[j] ^= x
                cur ^= col_xor[j]
                if len(heap) < k:
                    heapq.heappush(heap, cur)
                elif cur > heap[0]:
                    heapq.heapreplace(heap, cur)
        return heap[0]

#优化2:同样是一维滑动的思路 但是采用快速选择算法 期望是O(MN)
import random

class SolutionQuickSelect:
    def kthLargestValue(self, matrix: list[list[int]], k: int) -> int:
        n = len(matrix[0])
        col_xor = [0] * n
        vals = []
        for row in matrix:
            cur = 0
            for j, x in enumerate(row):
                col_xor[j] ^= x
                cur ^= col_xor[j]
                vals.append(cur)

        # 三路快选找第 k 大
        def quick_select(arr: list[int], target_k: int) -> int:
            pivot = random.choice(arr)
            big = [x for x in arr if x > pivot]
            equal = [x for x in arr if x == pivot]
            small = [x for x in arr if x < pivot]
            if target_k <= len(big):
                return quick_select(big, target_k)
            if target_k <= len(big) + len(equal):
                return pivot
            return quick_select(small, target_k - len(big) - len(equal))

        return quick_select(vals, k)