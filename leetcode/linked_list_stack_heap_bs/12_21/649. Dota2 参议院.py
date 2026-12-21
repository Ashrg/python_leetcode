"""
649. Dota2 参议院
中等
Dota2 的世界里有两个阵营：Radiant（天辉）和 Dire（夜魇）

Dota2 参议院由来自两派的参议员组成。现在参议院希望对一个 Dota2 游戏里的改变作出决定。他们以一个基于轮为过程的投票进行。在每一轮中，每一位参议员都可以行使两项权利中的一项：
- 禁止一名参议员的权利：参议员可以让另一位参议员在这一轮和随后的几轮中丧失所有的权利。
- 宣布胜利：如果参议员发现有权利投票的参议员都是同一个阵营的，他可以宣布胜利并决定在游戏中的有关变化。

给你一个字符串 senate 代表每个参议员的阵营。字母 'R' 和 'D' 分别代表了 Radiant（天辉）和 Dire（夜魇）。然后，如果有 n 个参议员，给定字符串的大小将是 n。

以轮为基础的过程从给定顺序的第一个参议员开始到最后一个参议员结束。这一过程将持续到投票结束。所有失去权利的参议员将在过程中被跳过。

假设每一位参议员都足够聪明，会为自己的政党做出最好的策略，你需要预测哪一方最终会宣布胜利并在 Dota2 游戏中决定改变。输出应该是 "Radiant" 或 "Dire" 。

示例 1：
输入：senate = "RD"
输出："Radiant"

示例 2：
输入：senate = "RDD"
输出："Dire"

提示：
n == senate.length
1 <= n <= 10^4
senate[i] 为 'R' 或 'D'
"""

from collections import deque


# 解法一：双队列贪心（各自存下标，小者淘汰大者后 +n 重新入队参加下一轮）
class Solution:
    def predictPartyVictory(self, senate: str) -> str:
        n = len(senate)
        r_q, d_q = deque(), deque()
        for i, ch in enumerate(senate):
            if ch == 'R':
                r_q.append(i)
            else:
                d_q.append(i)

        while r_q and d_q:
            r, d = r_q.popleft(), d_q.popleft()
            if r < d:
                r_q.append(r + n)
            else:
                d_q.append(d + n)
        return "Radiant" if r_q else "Dire"


# 解法二：单队列 + 欠账计数器（省掉一个队列，用 ban 记录待禁言人数）
class SolutionOneQueue:
    def predictPartyVictory(self, senate: str) -> str:
        q = deque(senate)
        r_cnt = senate.count('R')
        d_cnt = len(senate) - r_cnt
        ban_r = ban_d = 0

        while r_cnt and d_cnt:
            ch = q.popleft()
            if ch == 'R':
                if ban_r > 0:
                    ban_r -= 1
                    r_cnt -= 1
                else:
                    ban_d += 1
                    q.append(ch)
            else:
                if ban_d > 0:
                    ban_d -= 1
                    d_cnt -= 1
                else:
                    ban_r += 1
                    q.append(ch)
        return "Radiant" if r_cnt else "Dire"
