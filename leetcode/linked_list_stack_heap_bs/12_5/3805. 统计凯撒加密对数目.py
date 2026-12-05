""" 
3805. 统计凯撒加密对数目
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个由 n 个字符串组成的数组 words。每个字符串的长度均为 m 且仅包含小写英文字母。

如果我们可以通过执行以下操作任意次数（可能为零次）使得两个字符串 s 和 t 变得 相等，则称这两个字符串是 相似 的。

选择 s 或 t 。
将所选字符串中的 每个 字母替换为字母表中的下一个字母（循环替换）。'z' 之后的下一个字母是 'a'。
计算满足以下条件的下标对 (i, j) 的数量：

i < j
words[i] 和 words[j] 是 相似 的。
返回一个整数，表示此类下标对的数量。

 

示例 1：

输入： words = ["fusion","layout"]

输出： 1
"""

#构造单词内部步长list list完全相同的数对即为有效 但是list不能用于当哈希表的key 需要用tuple
from collections import defaultdict 
class Solution:
    def countPairs(self, words: list[str]) -> int:
        cnt = defaultdict(int)
        ans = 0

        for w in words:
            key =  []
            for i in range(1,len(w)):
                step = (ord(w[i]) - ord(w[i - 1])) % 26
                key.append(step)
            key_tuple = tuple(key)
            #更python的tuple构造方法 利用生成式
            # key = tuple((ord(word[i]) - ord(word[i-1])) % 26 for i in range(1, len(word)))
            ans += cnt[key_tuple]
            cnt[key_tuple] += 1
        
        return ans
