"""
124. 二叉树中的最大路径和
困难
二叉树中的 路径 被定义为一条节点序列，序列中每对相邻节点之间都存在一条边。同一个节点在一条路径序列中 至多出现一次 。该路径 至少包含一个 节点，且不一定经过根节点。

路径和 是路径中各节点值的总和。

给你一个二叉树的根节点 root ，返回其 最大路径和 。

示例 1：
输入：root = [1,2,3]
输出：6
解释：最优路径是 2 -> 1 -> 3 ，路径和为 2 + 1 + 3 = 6

示例 2：
输入：root = [-10,9,20,null,null,15,7]
输出：42
解释：最优路径是 15 -> 20 -> 7 ，路径和为 15 + 20 + 7 = 42

提示：
树中节点数目范围是 [1, 3 * 10^4]
-1000 <= Node.val <= 1000
"""

from typing import Optional


class TreeNode:
    def __init__(self, val: int = 0, left: "Optional[TreeNode]" = None, right: "Optional[TreeNode]" = None):
        self.val = val
        self.left = left
        self.right = right


# 解法一：后序树形 DP（返回单边最大向下贡献，同时以“左+根+右”更新全局最大路径和，时间 O(n)，空间 O(h)）
class Solution:
    def maxPathSum(self, root: Optional[TreeNode]) -> int:
        ans = float("-inf")

        def dfs(node: Optional[TreeNode]) -> int:
            nonlocal ans
            if not node:
                return 0
            # 子树贡献为负时直接舍弃（取 0）
            left = max(0, dfs(node.left))
            right = max(0, dfs(node.right))
            ans = max(ans, node.val + left + right)
            return node.val + max(left, right)

        dfs(root)
        return ans


# 解法二：显式栈迭代后序 DP（彻底避免深链树触发 Python 递归栈上限，时间 O(n)，空间 O(n)）
class SolutionIterative:
    def maxPathSum(self, root: Optional[TreeNode]) -> int:
        ans = float("-inf")
        gain = {None: 0}
        stack = [(root, False)]

        while stack:
            node, ready = stack.pop()
            if node is None:
                continue
            if ready:
                left = max(0, gain[node.left])
                right = max(0, gain[node.right])
                ans = max(ans, node.val + left + right)
                gain[node] = node.val + max(left, right)
            else:
                stack.append((node, True))
                stack.append((node.right, False))
                stack.append((node.left, False))
        return ans
