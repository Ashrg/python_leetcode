"""
114. 二叉树展开为链表
中等
给你二叉树的根结点 root ，请你将它展开为一个单链表：
- 展开后的单链表应该同样使用 TreeNode ，其中 right 子指针指向链表中下一个结点，而左子指针始终为 null 。
- 展开后的单链表应该与二叉树 先序遍历 顺序相同。

示例 1：
输入：root = [1,2,5,3,4,null,6]
输出：[1,null,2,null,3,null,4,null,5,null,6]

示例 2：
输入：root = []
输出：[]

示例 3：
输入：root = [0]
输出：[0]

提示：
树中结点数在范围 [0, 2000] 内
-100 <= Node.val <= 100

进阶：你可以使用原地算法（O(1) 额外空间）展开这棵树吗？
"""

from typing import Optional


class TreeNode:
    def __init__(self, val: int = 0, left: "Optional[TreeNode]" = None, right: "Optional[TreeNode]" = None):
        self.val = val
        self.left = left
        self.right = right


# 解法一：寻找左子树最右前驱（Morris 思想原地展开，时间 O(n)，空间 O(1)，满足进阶要求）
class Solution:
    def flatten(self, root: Optional[TreeNode]) -> None:
        cur = root
        while cur:
            if cur.left:
                # 找到左子树前序遍历的最后一个节点（最右节点）
                pre = cur.left
                while pre.right:
                    pre = pre.right
                pre.right = cur.right
                cur.right = cur.left
                cur.left = None
            cur = cur.right


# 解法二：逆前序（右 -> 左 -> 根）递归头插（代码极简，时间 O(n)，空间 O(h)）
class SolutionDFS:
    def flatten(self, root: Optional[TreeNode]) -> None:
        head = None

        def dfs(node: Optional[TreeNode]) -> None:
            nonlocal head
            if not node:
                return
            dfs(node.right)
            dfs(node.left)
            node.left = None
            node.right = head
            head = node

        dfs(root)
