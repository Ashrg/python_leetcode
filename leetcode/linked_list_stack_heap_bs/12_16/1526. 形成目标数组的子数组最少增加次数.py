""" 
1526. 形成目标数组的子数组最少增加次数
已解答
困难
相关标签
premium lock icon
相关企业
提示
给你一个整数数组 target 和一个数组 initial ，initial 数组与 target  数组有同样的大小，且一开始全部为 0 。

一次操作中，你可以从 initial 数组中选择 任何 子数组，并将每个值加 1。

返回从 initial 数组构造 target 数组的最少操作次数。

答案保证在 32 位整数以内。

 

示例 1：

输入：target = [1,2,3,2,1]
输出：3
解释：我们需要至少 3 次操作从 intial 数组得到 target 数组。
[0,0,0,0,0] 将下标为 0 到 4 的元素（包含二者）加 1 。
[1,1,1,1,1] 将下标为 1 到 3 的元素（包含二者）加 1 。
[1,2,2,2,1] 将下标为 2 的元素增加 1 。
[1,2,3,2,1] 得到了目标数组。
"""
from itertools import accumulate
#记录新增次数 
class Solution:
    def minNumberOperations(self, target: list[int]) -> int:
        n = len(target)
        
        pos_diff = [0] * n
        pos_diff[0] = target[0]
        for i in range(1, n):
            if target[i] > target[i - 1]:
                pos_diff[i] = target[i] - target[i - 1]
            else:
                pos_diff[i] = 0
                
        # 第二步：用 for 循环做前缀和累加
        acc = [0] * n
        acc[0] = pos_diff[0]
        for i in range(1, n):
            acc[i] = acc[i - 1] + pos_diff[i]
            
        # 第三步：返回最后一个位置累计的总次数
        return acc[-1]

#合并for循环
class Solution:
    def minNumberOperations(self, target: list[int]) -> int:
        ans = target[0]
        for i in range(1, len(target)):
            if target[i] > target[i - 1]:
                ans += target[i] - target[i - 1]
        return ans
    
# 朴素分治代码（最坏 O(n^2)，用线段树/ST表优化 RMQ 后为 O(n log n)）
class Solution:
    def minNumberOperations(self, target: list[int]) -> int:
        def dfs(l: int, r: int, base: int) -> int:
            if l > r:
                return 0
            # 找到区间最小值下标 m
            m = min(range(l, r + 1), key=lambda i: target[i])
            # 当前整段操作次数 + 左半部分 + 右半部分
            return (target[m] - base) + dfs(l, m - 1, target[m]) + dfs(m + 1, r, target[m])
            
        return dfs(0, len(target) - 1, 0)

#线段树优化
import sys

# 当 target 单调递增或递减时，分治递归深度可达 n (10^5)，必须调大 Python 默认递归栈限制
sys.setrecursionlimit(200000)


class Solution:
    def minNumberOperations(self, target: list[int]) -> int:
        n = len(target)
        # 线段树节点存储元组: (区间最小值, 最小值所在下标)
        tree = [(float('inf'), -1)] * (4 * n)

        def build(node: int, start: int, end: int) -> None:
            if start == end:
                tree[node] = (target[start], start)
                return
            mid = (start + end) // 2
            build(node * 2, start, mid)
            build(node * 2 + 1, mid + 1, end)
            # 合并左右子区间，取较小值（元组比较会自动按第一个元素 min_val 比较）
            tree[node] = min(tree[node * 2], tree[node * 2 + 1])

        def query(node: int, start: int, end: int, l: int, r: int) -> tuple[int, int]:
            # 完全覆盖当前查询区间
            if l <= start and end <= r:
                return tree[node]
            mid = (start + end) // 2
            res = (float('inf'), -1)
            if l <= mid:
                res = min(res, query(node * 2, start, mid, l, r))
            if r > mid:
                res = min(res, query(node * 2 + 1, mid + 1, end, l, r))
            return res

        # 1. O(n) 建树
        build(1, 0, n - 1)

        # 2. 分治求解，每次查询耗时 O(log n)，共递归 n 次
        def dfs(l: int, r: int, base: int) -> int:
            if l > r:
                return 0
            min_val, m = query(1, 0, n - 1, l, r)
            return (min_val - base) + dfs(l, m - 1, min_val) + dfs(m + 1, r, min_val)

        return dfs(0, n - 1, 0)
    
#单调栈
class Solution:
    def minNumberOperations(self, target: list[int]) -> int:
        # 栈底放 0 作为基准高度，数组末尾补 0 强制清空栈
        stack = [0]
        ans = 0
        
        for x in target + [0]:
            while stack[-1] > x:
                top = stack.pop()
                # top 这一层在当前位置结束，向下连接到 max(stack[-1], x)
                ans += top - max(stack[-1], x)
            if stack[-1] < x:
                stack.append(x)
                
        return ans