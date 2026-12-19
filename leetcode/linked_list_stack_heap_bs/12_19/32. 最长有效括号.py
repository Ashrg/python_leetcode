"""
32. 最长有效括号
困难
给你一个只包含 '(' 和 ')' 的字符串，找出最长有效（格式正确且连续）括号子串的长度。

提示：
0 <= s.length <= 3 * 10^4
s[i] 为 '(' 或 ')'
"""


# 解法一：栈存下标 + 哨兵 -1（经典必会，时间 O(n)，空间 O(n)）
# 不变量：栈底永远保存“最后一个未被匹配的 ')' 的下标”（初始用 -1 作为哨兵）。
# - 遇 '('：下标 i 入栈。
# - 遇 ')'：先弹出栈顶；
#   - 若栈为空，说明当前 ')' 无人匹配，将其下标 i 作为新的哨兵压入；
#   - 若栈非空，则以 i 结尾的最长有效括号长度为 i - st[-1]。
class Solution:
    def longestValidParentheses(self, s: str) -> int:
        st = [-1]
        ans = 0
        for i, ch in enumerate(s):
            if ch == '(':
                st.append(i)
            else:
                st.pop()
                if not st:
                    st.append(i)
                else:
                    ans = max(ans, i - st[-1])
        return ans


# 解法二：动态规划（时间 O(n)，空间 O(n)）
# dp[i] 表示以 s[i] 结尾的最长有效括号子串长度，仅当 s[i] == ')' 时可能非零：
# 1. s[i - 1] == '('：形如 "...()"，dp[i] = (dp[i - 2] if i >= 2 else 0) + 2
# 2. s[i - 1] == ')'：形如 "...))"，跳过前面那段合法子串 dp[i - 1]，
#    检查其前一个位置 prev = i - dp[i - 1] - 1 是否为 '('：
#    若是，则 dp[i] = dp[i - 1] + 2 + (dp[prev - 1] if prev >= 1 else 0)
class SolutionDP:
    def longestValidParentheses(self, s: str) -> int:
        n = len(s)
        dp = [0] * n
        ans = 0
        for i in range(1, n):
            if s[i] == ')':
                if s[i - 1] == '(':
                    dp[i] = (dp[i - 2] if i >= 2 else 0) + 2
                else:
                    prev = i - dp[i - 1] - 1
                    if prev >= 0 and s[prev] == '(':
                        dp[i] = dp[i - 1] + 2 + (dp[prev - 1] if prev >= 1 else 0)
                if dp[i] > ans:
                    ans = dp[i]
        return ans


# 解法三：双向贪心计数（空间最优，时间 O(n)，空间 O(1)）
# 从左到右扫一遍：记录 left / right，相等时更新答案；right > left 时清零。
# 注意单向漏掉左括号始终偏多的情况，如 "(()"，因此再从右到左对称扫一遍。
class SolutionTwoWay:
    def longestValidParentheses(self, s: str) -> int:
        ans = 0

        left = right = 0
        for ch in s:
            if ch == '(':
                left += 1
            else:
                right += 1
            if left == right:
                ans = max(ans, 2 * right)
            elif right > left:
                left = right = 0

        left = right = 0
        for ch in reversed(s):
            if ch == '(':
                left += 1
            else:
                right += 1
            if left == right:
                ans = max(ans, 2 * left)
            elif left > right:
                left = right = 0

        return ans
