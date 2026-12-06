""" 
3170. 删除星号以后字典序最小的字符串
已解答
中等
相关标签
premium lock icon
相关企业
给你一个字符串 s 。它可能包含任意数量的 '*' 字符。你的任务是删除所有的 '*' 字符。

当字符串还存在至少一个 '*' 字符时，你可以执行以下操作：

删除最左边的 '*' 字符，同时删除该星号字符左边一个字典序 最小 的字符。如果有多个字典序最小的字符，你可以删除它们中的任意一个。
请你返回删除所有 '*' 字符以后，剩余字符连接而成的 字典序最小 的字符串。

 

示例 1：

输入：s = "aaba*"

输出："aab"

解释：

删除 '*' 号和它左边的其中一个 'a' 字符。如果我们选择删除 s[3] ，s 字典序最小。

示例 2：

输入：s = "abc"

输出："abc"

解释：

字符串中没有 '*' 字符。

 

提示：

1 <= s.length <= 105
s 只含有小写英文字母和 '*' 字符。
输入保证操作可以删除所有的 '*' 字符。
"""
from collections import defaultdict
#用栈记录字母下标 删除位置为最小字母的最大小标
class Solution:
    def clearStars(self, s: str) -> str:
        stacks = defaultdict(list)
        st = list(s)

        for i, x in enumerate(st):
            if x!= '*':
                stacks[x].append(i)
            else:
                for ch in "abcdefghijklmnopqrstuvwxyz":
                    if stacks[ch]:
                        del_idx = stacks[ch].pop()
                        st[del_idx] = ''
                        st[i] = ''
                        break
        
        return ''.join(st)


#速度更快
class Solution:
    def clearStars(self, s: str) -> str:
        stacks = [[] for _ in range(26)]  # 索引 0~25 对应 'a'~'z'
        s_list = list(s)

        for i, c in enumerate(s_list):
            if c != '*':
                stacks[ord(c) - ord('a')].append(i)
            else:
                for st in stacks:  # 从下标 0 ('a') 扫到 25 ('z')
                    if st:
                        s_list[st.pop()] = ''
                        s_list[i] = ''
                        break

        return ''.join(s_list)