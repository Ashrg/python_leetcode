""" 
2327. 知道秘密的人数
中等
相关标签
premium lock icon
相关企业
提示
在第 1 天，有一个人发现了一个秘密。

给你一个整数 delay ，表示每个人会在发现秘密后的 delay 天之后，每天 给一个新的人 分享 秘密。同时给你一个整数 forget ，表示每个人在发现秘密 forget 天之后会 忘记 这个秘密。一个人 不能 在忘记秘密那一天及之后的日子里分享秘密。

给你一个整数 n ，请你返回在第 n 天结束时，知道秘密的人数。由于答案可能会很大，请你将结果对 109 + 7 取余 后返回。

 
"""
#dp 维护diff和dp
class Solution:
    def peopleAwareOfSecret(self, n: int, delay: int, forget: int) -> int:
        MOD = 10**9 + 7
        diff = [0]*(n + 1)
        dp = [0]*(n + 1)
        
        dp[1] = 1
        share = 0
        
        for i in range(1, n + 1):
            share = (share + diff[i])%MOD
            if i >= 2:
                dp[i] = share
            
            if i + delay <= n:
                diff[i + delay] = (diff[i + delay] + dp[i])%MOD
            
            if i + forget <= n:
                diff[i + forget] = (diff[i + forget] - dp[i])%MOD
        
        return sum(dp[n - forget + 1:n + 1])%MOD
            
        
#dp+前缀和    
class Solution:
    def peopleAwareOfSecret(self, n: int, delay: int, forget: int) -> int:
        MOD = 10**9 + 7
        # pre[i] 表示前 i 天新增知情人数的前缀和
        pre = [0] * (n + 1)
        pre[1] = 1

        for i in range(2, n + 1):
            # 第 i 天的新人数 = dp[max(1, i - forget + 1) .. max(0, i - delay)] 之和
            right = max(0, i - delay)
            left = max(0, i - forget)
            dp_i = (pre[right] - pre[left]) % MOD
            pre[i] = (pre[i - 1] + dp_i) % MOD

        # 最终答案 = dp[n - forget + 1 .. n] 之和
        return (pre[n] - pre[n - forget]) % MOD
    
#二维dp的写法  
class Solution:
    def peopleAwareOfSecret(self, n: int, delay: int, forget: int) -> int:
        MOD = 10**9 + 7
        # dp[i][j]: 第 i 天时，恰好知道秘密 j + 1 天的人数
        dp = [[0] * forget for _ in range(n + 1)]
        dp[1][0] = 1

        for i in range(2, n + 1):
            # 1. 老成员资历全部 +1 天
            for j in range(1, forget):
                dp[i][j] = dp[i - 1][j - 1]
            # 2. 资历在 [delay, forget - 1] 的老成员每人拉来 1 个新人
            dp[i][0] = sum(dp[i][delay:forget]) % MOD

        return sum(dp[n]) % MOD

#双端队列滚动优化
from collections import deque


class Solution:
    def peopleAwareOfSecret(self, n: int, delay: int, forget: int) -> int:
        MOD = 10**9 + 7

        # 第 1 天结束时的初始状态：
        # wait_q 长度为 delay，最右端放入 1 个刚知道秘密 1 天的初始人员
        wait_q = deque([0] * (delay - 1) + [1])
        # share_q 长度为 forget - delay，第 1 天尚无人达到分享资格
        share_q = deque([0] * (forget - delay))
        share_sum = 0  # 实时记录 share_q 中的总人数

        for _ in range(2, n + 1):
            # 1. 满 forget 天的人遗忘，移出传播区
            forgotten = share_q.popleft()
            share_sum = (share_sum - forgotten) % MOD

            # 2. 满 delay 天的人转正，从酝酿区进入传播区
            graduated = wait_q.popleft()
            share_q.append(graduated)
            share_sum = (share_sum + graduated) % MOD

            # 3. 传播区每人拉来 1 个新人，进入酝酿区队尾
            wait_q.append(share_sum)

        # 第 n 天结束时，两个队列里的所有人均未遗忘
        return (sum(wait_q) + share_sum) % MOD