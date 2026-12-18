""" 

1209. 删除字符串中的所有相邻重复项 II
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个字符串 s，「k 倍重复项删除操作」将会从 s 中选择 k 个相邻且相等的字母，并删除它们，使被删去的字符串的左侧和右侧连在一起。

你需要对 s 重复进行无限次这样的删除操作，直到无法继续为止。

在执行完所有删除操作后，返回最终得到的字符串。

本题答案保证唯一。
"""

class Solution:
    def removeDuplicates(self, s: str, k: int) -> str:
        st = []  # 每个元素存 [ch, count]
        for ch in s:
            if st and st[-1][0] == ch:
                st[-1][1] += 1
            else:
                st.append([ch, 1])

            if st[-1][1] == k:
                st.pop()

        return ''.join(ch * cnt for ch, cnt in st)