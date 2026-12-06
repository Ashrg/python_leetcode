""" 
1930. 长度为 3 的不同回文子序列

给你一个字符串 s ，返回 s 中 长度为 3 的不同回文子序列 的个数。

即便存在多种方法来构建相同的子序列，但相同的子序列只计数一次。

回文 是正着读和反着读一样的字符串。

子序列 是由原字符串删除其中部分字符（也可以不删除）且不改变剩余字符之间相对顺序形成的一个新字符串。

例如，"ace" 是 "abcde" 的一个子序列。
 

示例 1：

输入：s = "aabca"
输出：3
解释：长度为 3 的 3 个回文子序列分别是：
- "aba" ("aabca" 的子序列)
- "aaa" ("aabca" 的子序列)
- "aca" ("aabca" 的子序列)
示例 2：

输入：s = "adc"
输出：0
解释："adc" 不存在长度为 3 的回文子序列。
示例 3：

输入：s = "bbcbaba"
输出：4
解释：长度为 3 的 4 个回文子序列分别是：
- "bbb" ("bbcbaba" 的子序列)
- "bcb" ("bbcbaba" 的子序列)
- "bab" ("bbcbaba" 的子序列)
- "aba" ("bbcbaba" 的子序列)
 
"""
from collections import Counter

class Solution:
    def countPalindromicSubsequence(self, s: str) -> int:
        left = Counter()
        right = Counter(s)
        seen = set()
        ans = 0

        for mid in s:
            #维护right 哈希值为0 了直接删 加速判断
            right[mid] -= 1
            #一种提效方法 left只用基础set right提前删去归零元素 不进if循环
            #if right[mid] == 0:
            #    del right[mid]  # 频次归零就删掉，保证 right.keys() 只含当前右侧存在的字母
            
            # left 和 right.keys() 最多各 26 个元素，求交集也是 O(26)
            #for c in left & right.keys():
            #    seen.add((c, mid))

            for c in left:
                if right[c] > 0 and left[c] > 0:
                    seen.add((c,mid))
            
            left[mid] += 1
        
        ans = len(seen)

        return ans
             

#另一种枚举中间的方法 用位运算来减少复杂度
class Solution:
    def countPalindromicSubsequence(self, s: str) -> int:
        n = len(s)
        # 预处理后缀字符掩码
        suf = [0] * (n + 1)
        for i in range(n - 1, -1, -1):
            suf[i] = suf[i + 1] | (1 << (ord(s[i]) - ord('a')))

        ans = [0] * 26  # ans[mid] 记录以 mid 为中心时，所有合法两侧字符的集合
        pre = 0         # 前缀字符掩码

        for j, ch in enumerate(s):
            mid = ord(ch) - ord('a')
            # pre & suf[j + 1] 瞬间找出 j 左右两边共有的所有字母
            ans[mid] |= pre & suf[j + 1]
            pre |= 1 << mid

        return sum(mask.bit_count() for mask in ans)
    
#另一种思路 由于此题要求左右值相等 可以考虑枚举两边+贪心来做
class Solution:
    def countPalindromicSubsequence(self, s: str) -> int:
        ans = 0
        # 枚举 26 个小写字母作为回文串的两端
        for c in set(s):
            l = s.find(c)
            r = s.rfind(c)
            if r - l > 1:
                # 统计 (l, r) 之间不同字符的个数
                ans += len(set(s[l + 1 : r]))
        return ans