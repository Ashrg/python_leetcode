"""
1190. 反转每对括号间的子串
中等
给出一个字符串 s（仅含有小写英文字母和括号）。

请你按照从括号内到外的顺序，逐层反转每对匹配括号中的字符串，并返回最终的结果。

注意，您的结果中 不应 包含任何括号。

示例 1：
输入：s = "(abcd)"
输出："dcba"

示例 2：
输入：s = "(u(love)i)"
输出："iloveu"
解释：先反转子字符串 "love" ，然后反转整个字符串。

示例 3：
输入：s = "(ed(et(oc))el)"
输出："leetcode"
解释：先反转子字符串 "oc" ，接着反转 "etco" ，然后反转整个字符串。

提示：
1 <= s.length <= 2000
s 中只有小写英文字母和括号
题目测试用例确保所有括号都是成对出现的
"""


# 解法一：栈模拟（遇 '(' 保存外层，遇 ')' 反转当前层并拼回外层），时间 O(n^2)
class SolutionStack:
    def reverseParentheses(self, s: str) -> str:
        st = []
        cur = []
        for ch in s:
            if ch == '(':
                st.append(cur)
                cur = []
            elif ch == ')':
                cur.reverse()
                cur = st.pop() + cur
            else:
                cur.append(ch)
        return ''.join(cur)


# 解法二：预处理配对括号 + 虫洞跳转（遇括号跳到配对位置并反向走），严格时间 O(n)
class Solution:
    def reverseParentheses(self, s: str) -> str:
        n = len(s)
        pair = [0] * n
        st = []
        for i, ch in enumerate(s):
            if ch == '(':
                st.append(i)
            elif ch == ')':
                j = st.pop()
                pair[i] = j
                pair[j] = i

        res = []
        i, d = 0, 1
        while i < n:
            if s[i] in "()":
                i = pair[i]
                d = -d
            else:
                res.append(s[i])
            i += d
        return ''.join(res)
