"""
1888. 使二进制字符串字符交替的最少反转次数

给你一个二进制字符串 s 。你可以按任意顺序执行以下两种操作任意次：

类型 1 ：删除 字符串 s 的第一个字符并将它 添加 到字符串结尾。
类型 2 ：选择 字符串 s 中任意一个字符并将该字符 反转 ，也就是如果值为 '0' ，则反转得到 '1' ，反之亦然。
请你返回使 s 变成 交替 字符串的前提下， 类型 2 的 最少 操作次数 。

我们称一个字符串是 交替 的，需要满足任意相邻字符都不同。

比方说，字符串 "010" 和 "1010" 都是交替的，但是字符串 "0100" 不是。
 

示例 1：

输入：s = "111000"
输出：2
解释：执行第一种操作两次，得到 s = "100011" 。
然后对第三个和第六个字符执行第二种操作，得到 s = "101010" 。
示例 2：

输入：s = "010"
输出：0
解释：字符串已经是交替的。
示例 3：

输入：s = "1110"
输出：1
解释：对第二个字符执行第二种操作，得到 s = "1010" 。
 

提示：

1 <= s.length <= 105
s[i] 要么是 '0' ，要么是 '1' 。
    """
    
class Solution:
    def minFlips(self, s: str) -> int:
        #不考虑类型1 次数 直接首尾拼接一个s + s[:n - 1] 一次取n个长度的窗口 与01序列和10序列比较要改变的次数  核心在于结果的形式必定为01序列和10序列 通过记录和目标序列的不同来解决 观察到01子串和10子串操作2的和为原长度n 只维护一个

        n = len(s)

        ss = s + s[:n-1]
        cnt01 = 0
        min_ans = 0
        for i, ch in enumerate(s):
            if i%2 == 0:
                if ch != '0':
                    cnt01 += 1
            else:
                if ch != '1':
                    cnt01 += 1
        
        if cnt01 == 0 or cnt01 == n:
            return 0
        
        min_ans = min(cnt01, n - cnt01)
        flag = False

        if n%2 == 0:
            flag = True
        for out_c, in_c in zip(ss[:n],ss[n:]):
            if flag:#0101
                cnt01 = n - cnt01 #平移一位
                if out_c == '0':
                    cnt01 -= 1
                if in_c != '1':
                    cnt01 += 1
            else:#010
                cnt01 = n  - cnt01 #平移一位
                if out_c == '0':
                    cnt01 -= 1
                if in_c != '0':
                    cnt01 += 1
            min_ans = min(min_ans, cnt01, n - cnt01)
            if min_ans == 0:
                return 0
        
        return min_ans


class Solution:
    def minFlips(self, s: str) -> int:
        n = len(s)
        target = "01"
        cnt = sum(ch != target[i % 2] for i, ch in enumerate(s))
        min_ans = min(cnt, n - cnt)
        if n % 2 == 0 or min_ans == 0:   # 顺便剪枝：n 为偶数时循环移位不会改变最小反转数
            return min_ans

        ss = s + s[:n - 1]
        for i in range(n - 1):
            if ss[i] != target[i % 2]:           # 左端出窗
                cnt -= 1
            if ss[i + n] != target[(i + n) % 2]: # 右端入窗
                cnt += 1
            min_ans = min(min_ans, cnt, n - cnt)
            if min_ans == 0:
                return 0
        return min_ans