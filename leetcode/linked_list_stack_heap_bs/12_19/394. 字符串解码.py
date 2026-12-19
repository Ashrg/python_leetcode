"""
394. 字符串解码
中等
给定一个经过编码的字符串，返回它解码后的字符串。

编码规则为: k[encoded_string]，表示其中方括号内部的 encoded_string 正好重复 k 次。
注意 k 保证为正整数。

你可以认为输入字符串总是有效的；输入字符串中没有额外的空格，
且输入的方括号总是符合格式要求的。

此外，你可以认为原始数据不包含数字，所有的数字只表示重复的次数 k ，
例如不会出现像 3a 或 2[4] 的输入。

提示：
1 <= s.length <= 30
s 由小写英文字母、数字和方括号 '[]' 组成
s 保证是一个有效的输入。
"""


# 解法一：辅助栈（推荐，面试最稳，时间 O(len(ans))，空间 O(len(ans))）
# 维护当前层的 (重复次数 num, 当前已拼接字符串 cur)：
# - 遇数字：num = num * 10 + int(ch)（处理多位数字，如 12[a]）
# - 遇 '['：将 (cur, num) 压栈，重置 cur = '' 和 num = 0
# - 遇 ']'：弹出 (prev_str, repeat)，cur = prev_str + cur * repeat
# - 遇字母：cur += ch
class Solution:
    def decodeString(self, s: str) -> str:
        st = []
        cur = []
        num = 0
        for ch in s:
            if ch.isdigit():
                num = num * 10 + int(ch)
            elif ch == '[':
                st.append((''.join(cur), num))
                cur = []
                num = 0
            elif ch == ']':
                prev_str, repeat = st.pop()
                cur = [prev_str + ''.join(cur) * repeat]
            else:
                cur.append(ch)
        return ''.join(cur)


# 解法二：递归下降解析（DFS，遇 '[' 递归，遇 ']' 返回，时间 O(len(ans))，空间 O(嵌套深度 + len(ans))）
# 与栈解法本质完全等价，只是把显式栈换成了调用栈，适合用来过渡到更复杂的表达式解析（如 224 / 726 / 1106）。
class SolutionDFS:
    def decodeString(self, s: str) -> str:
        i = 0
        n = len(s)

        def dfs() -> str:
            nonlocal i
            res = []
            num = 0
            while i < n:
                ch = s[i]
                if ch.isdigit():
                    num = num * 10 + int(ch)
                    i += 1
                elif ch == '[':
                    i += 1
                    sub = dfs()
                    res.append(sub * num)
                    num = 0
                elif ch == ']':
                    i += 1
                    return ''.join(res)
                else:
                    res.append(ch)
                    i += 1
            return ''.join(res)

        return dfs()
