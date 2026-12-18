""" 
3412. 计算字符串的镜像分数
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个字符串 s。

英文字母中每个字母的 镜像 定义为反转字母表之后对应位置上的字母。例如，'a' 的镜像是 'z'，'y' 的镜像是 'b'。

最初，字符串 s 中的所有字符都 未标记 。

字符串 s 的初始分数为 0 ，你需要对其执行以下过程：

从左到右遍历字符串。
对于每个下标 i，找到距离最近的 未标记 下标 j，下标 j 需要满足 j < i 且 s[j] 是 s[i] 的镜像。然后 标记 下标 i 和 j，总分加上 i - j 的值。
如果对于下标 i，不存在满足条件的下标 j，则跳过该下标，继续处理下一个下标，不需要进行标记。
返回最终的总分。

 
"""

class Solution:
    def calculateScore(self, s: str) -> int:
        stack = [[] for i in range(26)]
        ans = 0
        for i in range(len(s)):
            cur = ord(s[i]) - ord("a")
            mir = 25 - cur
            if stack[mir]:
                ans += i - stack[mir].pop()
            else:
                stack[cur].append(i)
        return ans