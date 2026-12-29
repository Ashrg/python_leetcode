"""
437. 路径总和 III
中等
给定一个二叉树的根节点 root ，和一个整数 targetSum ，求该二叉树里节点值之和等于 targetSum 的 路径 的数目。

路径 不需要从根节点开始，也不需要在叶子节点结束，但是路径方向必须是向下的（只能从父节点到子节点）。

示例 1：
输入：root = [10,5,-3,3,2,null,11,3,-2,null,1], targetSum = 8
输出：3
解释：和等于 8 的路径有 3 条，如图所示。

示例 2：
输入：root = [5,4,8,11,null,13,4,7,2,null,null,5,1], targetSum = 22
输出：3

提示:
二叉树的节点个数的范围是 [0,1000]
-10^9 <= Node.val <= 10^9
-1000 <= targetSum <= 1000
"""

from collections import defaultdict
from typing import Optional


class TreeNode:
    def __init__(self, val: int = 0, left: "Optional[TreeNode]" = None, right: "Optional[TreeNode]" = None):
        self.val = val
        self.left = left
        self.right = right


# 解法一：树上前缀和 + 回溯哈希计数（560 题搬到树上，时间 O(n)，空间 O(n)，最优）
class Solution:
    def pathSum(self, root: Optional[TreeNode], targetSum: int) -> int:
        cnt = defaultdict(int)
        cnt[0] = 1
        ans = 0

        def dfs(node: Optional[TreeNode], cur_sum: int) -> None:
            nonlocal ans
            if not node:
                return
            cur_sum += node.val
            # 先查再加，防止 targetSum == 0 时把空路径误计入
            ans += cnt[cur_sum - targetSum]
            cnt[cur_sum] += 1
            dfs(node.left, cur_sum)
            dfs(node.right, cur_sum)
            cnt[cur_sum] -= 1  # 回溯撤销当前节点，避免影响兄弟分支

        dfs(root, 0)
        return ans


# 解法二：双重递归（枚举每个节点作为路径起点向下累加，时间最坏 O(n^2)，空间 O(h)）
class SolutionDoubleDFS:
    def pathSum(self, root: Optional[TreeNode], targetSum: int) -> int:
        def count_from(node: Optional[TreeNode], remain: int) -> int:
            if not node:
                return 0
            res = 1 if node.val == remain else 0
            res += count_from(node.left, remain - node.val)
            res += count_from(node.right, remain - node.val)
            return res

        if not root:
            return 0
        return (
            count_from(root, targetSum)
            + self.pathSum(root.left, targetSum)
            + self.pathSum(root.right, targetSum)
        )
