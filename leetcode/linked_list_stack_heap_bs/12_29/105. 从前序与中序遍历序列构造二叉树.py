"""
105. 从前序与中序遍历序列构造二叉树
中等
给定两个整数数组 preorder 和 inorder ，其中 preorder 是二叉树的先序遍历， inorder 是同一棵树的中序遍历，请构造二叉树并返回其根节点。

示例 1:
输入: preorder = [3,9,20,15,7], inorder = [9,3,15,20,7]
输出: [3,9,20,null,null,15,7]

示例 2:
输入: preorder = [-1], inorder = [-1]
输出: [-1]

提示:
1 <= preorder.length <= 3000
inorder.length == preorder.length
-3000 <= preorder[i], inorder[i] <= 3000
preorder 和 inorder 均 无重复 元素
inorder 均出现在 preorder
preorder 保证 为二叉树的前序遍历序列
inorder 保证 为二叉树的中序遍历序列
"""

from typing import List, Optional


class TreeNode:
    def __init__(self, val: int = 0, left: "Optional[TreeNode]" = None, right: "Optional[TreeNode]" = None):
        self.val = val
        self.left = left
        self.right = right


# 解法一：哈希定位中序根 + 指针区间递归分治（避免数组切片，时间 O(n)，空间 O(n)）
class Solution:
    def buildTree(self, preorder: List[int], inorder: List[int]) -> Optional[TreeNode]:
        in_pos = {v: i for i, v in enumerate(inorder)}

        def build(pre_l: int, pre_r: int, in_l: int, in_r: int) -> Optional[TreeNode]:
            if pre_l > pre_r:
                return None
            root_val = preorder[pre_l]
            mid = in_pos[root_val]
            left_size = mid - in_l
            left = build(pre_l + 1, pre_l + left_size, in_l, mid - 1)
            right = build(pre_l + left_size + 1, pre_r, mid + 1, in_r)
            return TreeNode(root_val, left, right)

        n = len(preorder)
        return build(0, n - 1, 0, n - 1)


# 解法二：单调栈式迭代构造（无递归栈溢出风险，时间 O(n)，空间 O(h)）
class SolutionIterative:
    def buildTree(self, preorder: List[int], inorder: List[int]) -> Optional[TreeNode]:
        root = TreeNode(preorder[0])
        stack = [root]
        in_idx = 0

        for val in preorder[1:]:
            node = stack[-1]
            # 只要栈顶还没到当前中序最左节点，新节点一定是栈顶的左孩子
            if node.val != inorder[in_idx]:
                node.left = TreeNode(val)
                stack.append(node.left)
            else:
                # 弹栈直至最后一个与中序匹配的祖先，新节点挂在其右子树
                while stack and stack[-1].val == inorder[in_idx]:
                    node = stack.pop()
                    in_idx += 1
                node.right = TreeNode(val)
                stack.append(node.right)
        return root
