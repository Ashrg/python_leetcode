"""
1249. 移除无效的括号
中等
给你一个由 '('、')' 和小写字母组成的字符串 s。

你需要从字符串中删除最少数目的 '(' 或者 ')' （可以删除任意位置的括号），
使得剩下的「括号字符串」有效。

请返回任意一个有效字符串。

有效「括号字符串」应当符合以下任意一条要求：
- 空字符串或只包含小写字母的字符串
- 可以被写作 AB（A 连接 B）的字符串，其中 A 和 B 都是有效「括号字符串」
- 可以被写作 (A) 的字符串，其中 A 是一个有效的「括号字符串」

提示：
1 <= s.length <= 10^5
s[i] 可能是 '('、')' 或英文小写字母
"""


# 解法一：栈记录下标 + 原地标记（最推荐，时间 O(n)，空间 O(n)）
# 1. 遍历字符串，遇 '(' 入栈下标；遇 ')' 时若栈非空则配对弹出，否则说明该 ')' 无效，直接置空。
# 2. 遍历结束后，栈中剩余的都是未配对的 '(' 下标，全部置空。
class Solution:
    def minRemoveToMakeValid(self, s: str) -> str:
        chars = list(s)
        st = []
        for i, ch in enumerate(chars):
            if ch == '(':
                st.append(i)
            elif ch == ')':
                if st:
                    st.pop()
                else:
                    chars[i] = ''
        for i in st:
            chars[i] = ''
        return ''.join(chars)


# 解法二：两次遍历（正序删多余 ')'，逆序删多余 '('，时间 O(n)，空间 O(n)）
# 不需要显式维护栈，只用 balance 计数器即可；
# 面试追问“如果不用栈怎么做？”时可直接切到此解法。
class SolutionTwoPass:
    def minRemoveToMakeValid(self, s: str) -> str:
        # 第一遍：删除无法与前面 '(' 匹配的 ')'
        first = []
        balance = 0
        for ch in s:
            if ch == '(':
                balance += 1
                first.append(ch)
            elif ch == ')':
                if balance > 0:
                    balance -= 1
                    first.append(ch)
            else:
                first.append(ch)

        # 第二遍：从右向左删除多余的 '('（共 balance 个）
        if balance == 0:
            return ''.join(first)

        res = []
        for ch in reversed(first):
            if ch == '(' and balance > 0:
                balance -= 1
                continue
            res.append(ch)
        res.reverse()
        return ''.join(res)
