"""
767. 重构字符串
中等
给定一个字符串 s ，检查是否能重新排布其中的字母，使得两相邻的字符不同。

返回 s 的任意可能的重新排列。若不可行，返回空字符串 "" 。

示例 1:
输入: s = "aab"
输出: "aba"

示例 2:
输入: s = "aaab"
输出: ""

提示:
1 <= s.length <= 500
s 只包含小写字母
"""

from collections import Counter
import heapq


# 解法一：最大堆贪心（每次取剩余频次最高的两个不同字符交替放，时间 O(n log Σ)，易于推广到间隔 k）
class Solution:
    def reorganizeString(self, s: str) -> str:
        n = len(s)
        cnt = Counter(s)
        if max(cnt.values()) > (n + 1) // 2:
            return ""

        h = [(-c, ch) for ch, c in cnt.items()]
        heapq.heapify(h)
        ans = []
        while len(h) >= 2:
            c1, ch1 = heapq.heappop(h)
            c2, ch2 = heapq.heappop(h)
            ans.append(ch1)
            ans.append(ch2)
            if c1 + 1 < 0:
                heapq.heappush(h, (c1 + 1, ch1))
            if c2 + 1 < 0:
                heapq.heappush(h, (c2 + 1, ch2))
        if h:
            ans.append(h[0][1])
        return "".join(ans)


# 解法二：偶奇下标交替填槽（先把最高频字符铺在偶数位，严格线性时间 O(n + Σ)，空间 O(n)）
class SolutionOddEven:
    def reorganizeString(self, s: str) -> str:
        n = len(s)
        cnt = Counter(s)
        max_ch, max_cnt = cnt.most_common(1)[0]
        if max_cnt > (n + 1) // 2:
            return ""

        res = [""] * n
        idx = 0
        # 最高频字符必须先填偶数位，保证后续字符即使从偶位折返到奇位也不会自撞
        for _ in range(max_cnt):
            res[idx] = max_ch
            idx += 2
        del cnt[max_ch]

        for ch, c in cnt.items():
            for _ in range(c):
                if idx >= n:
                    idx = 1
                res[idx] = ch
                idx += 2
        return "".join(res)
