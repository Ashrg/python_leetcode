"""
227. 基本计算器 II
中等
给你一个字符串表达式 s ，请你实现一个基本计算器来计算并返回它的值。

整数除法仅保留整数部分。

你可以假设给定的表达式总是有效的。所有中间结果将在 [-2^31, 2^31 - 1] 的范围内。

注意：不允许使用任何将字符串作为数学表达式计算的内置函数，比如 eval() 。

示例 1：
输入：s = "3+2*2"
输出：7

示例 2：
输入：s = " 3/2 "
输出：1

示例 3：
输入：s = " 3+5 / 2 "
输出：5

提示：
1 <= s.length <= 3 * 10^5
s 由整数和算符 ('+', '-', '*', '/') 组成，中间由一些空格隔开
s 表示一个 有效表达式
表达式中的所有整数都是非负整数，且在范围 [0, 2^31 - 1] 内
题目数据保证答案是一个 32-bit 整数
"""


# 解法一：栈延后求和（遇 + - 入栈带符号项，遇 * / 直接与栈顶合并）
class Solution:
    def calculate(self, s: str) -> int:
        st = []
        num = 0
        sign = '+'
        for i, ch in enumerate(s):
            if ch.isdigit():
                num = num * 10 + int(ch)
            if ch in "+-*/" or i == len(s) - 1:
                if sign == '+':
                    st.append(num)
                elif sign == '-':
                    st.append(-num)
                elif sign == '*':
                    st.append(st.pop() * num)
                elif sign == '/':
                    st.append(int(st.pop() / num))
                sign = ch
                num = 0
        return sum(st)


# 解法二：O(1) 空间变量法（只维护总和 ans 与上一项 last，省掉栈）
class SolutionO1:
    def calculate(self, s: str) -> int:
        ans = 0
        last = 0
        num = 0
        sign = '+'
        for i, ch in enumerate(s):
            if ch.isdigit():
                num = num * 10 + int(ch)
            if ch in "+-*/" or i == len(s) - 1:
                if sign == '+':
                    ans += last
                    last = num
                elif sign == '-':
                    ans += last
                    last = -num
                elif sign == '*':
                    last *= num
                elif sign == '/':
                    last = int(last / num)
                sign = ch
                num = 0
        return ans + last
