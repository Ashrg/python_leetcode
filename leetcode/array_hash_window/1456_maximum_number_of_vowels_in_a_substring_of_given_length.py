# 1456. 定长子串中元音的最大数目
# 链接：https://leetcode.cn/problems/maximum-number-of-vowels-in-a-substring-of-given-length/
# 难度：中等
# 标签：字符串、滑动窗口
# 日期：2026-11-30
#
# 给你字符串 s 和整数 k 。
# 请返回字符串 s 中长度为 k 的单个子字符串中可能包含的最大元音字母数。
# 英文中的 元音字母 为（a, e, i, o, u）。
#
# ### 示例
#
# - 输入：`s = "abciiidef", k = 3`，输出：`3`（子字符串 `"iii"` 包含 3 个元音字母）
# - 输入：`s = "aeiou", k = 2`，输出：`2`（任意长度为 2 的子字符串都包含 2 个元音字母）
# - 输入：`s = "leetcode", k = 3`，输出：`2`（`"lee"`、`"eet"` 和 `"ode"` 都包含 2 个元音字母）
#
# ### 提示
#
# - `1 <= s.length <= 10^5`
# - `s` 由小写英文字母组成
# - `1 <= k <= s.length`

"""初版答案 双重for循环暴力解 字符串过长时候超时
class Solution:
    def maxVowels(self, s: str, k: int) -> int:
        vowels = set("aeiou")
        cnt = 0
        ans = 0

        for right, ch in enumerate(s):
            # 1. 右端字符入窗
            if ch in vowels:
                cnt += 1

            # 窗口长度不足 k 时继续扩展
            if right < k - 1:
                continue

            # 2. 更新答案（达到理论上限 k 直接剪枝返回）
            ans = max(ans, cnt)
            if ans == k:
                return k

            # 3. 左端字符出窗，复用中间统计结果实现 O(n)
            if s[right - k + 1] in vowels:
                cnt -= 1

        return ans
"""

#滑动窗口思路: 创建一个长度为k的窗口(提前处理特殊情况如字符串长度小于k) 每次窗口滑动时加进去的元素和移出的元素对结果的影响 复杂度O(n)
class Solution:
    def maxVowels(self, s: str, k: int) -> int:
        voewls = "aeiou"
        cnt = 0
        ans = 0
        length = len(s)

        if length <= k:
            for i in range(length):
                if s[i] in voewls:
                    cnt += 1
            ans = cnt
            return ans
        
        for i in range(k):
            if s[i] in voewls:
                cnt += 1
        
        if cnt == k:
            return cnt
        
        ans = cnt

        for num in range(length - k ):
        #num代表窗口的最左侧 遍历直到字符串最后一个ch

            if s[num + k] in voewls:
                cnt += 1

            if s[num] in voewls:
                cnt -= 1
            
            ans = max(ans, cnt)

            if ans == k:
                return k

        return ans

"""     更python的写法
        for c in s[:k]:
            if c in vowel:
                currcount+=1
                """