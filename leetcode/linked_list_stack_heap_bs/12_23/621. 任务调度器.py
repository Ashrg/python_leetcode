"""
621. 任务调度器
中等
给你一个用字符数组 tasks 表示的 CPU 需要执行的任务列表，用字母 A 到 Z 表示，以及一个冷却时间 n。每个周期或时间间隔允许完成一项任务。任务可以按任何顺序完成，但有一个限制：两个 相同种类 的任务之间必须有长度为 n 的冷却时间。

计算完成所有任务所需要的 最短时间间隔 。

示例 1：
输入：tasks = ["A","A","A","B","B","B"], n = 2
输出：8
解释：
在完成任务 A 之后，你必须等待两个间隔。对任务 B 来说也是一样。在第三个间隔，CPU 执行任务 A，在第四个间隔，CPU 执行任务 B。在第五个和第六个间隔，CPU 处于待命状态。在第七个间隔，CPU 执行任务 A，在第八个间隔，CPU 执行任务 B。
另一种可能的执行顺序是：A -> B -> (待命) -> A -> B -> (待命) -> A -> B。

示例 2：
输入：tasks = ["A","C","A","B","D","B"], n = 1
输出：6
解释：一种可能的执行顺序是：A -> B -> C -> D -> A -> B。

示例 3：
输入：tasks = ["A","A","A","B","B","B"], n = 3
输出：10
解释：一种可能的执行顺序是：A -> B -> (待命) -> (待命) -> A -> B -> (待命) -> (待命) -> A -> B。

提示：
1 <= tasks.length <= 10^4
tasks[i] 为大写英文字母
0 <= n <= 100
"""

from collections import Counter, deque
import heapq
from typing import List


# 解法一：贪心桶构造公式（时间 O(m + Σ)，空间 O(Σ)，最优）
class Solution:
    def leastInterval(self, tasks: List[str], n: int) -> int:
        cnt = Counter(tasks)
        max_cnt = max(cnt.values())
        # 并列最高频的任务数会落在最后一轮末尾
        max_num = sum(1 for v in cnt.values() if v == max_cnt)
        # 若其他任务足以填满所有空闲槽，则最短时间即为任务总数
        return max(len(tasks), (max_cnt - 1) * (n + 1) + max_num)


# 解法二：最大堆 + 冷却队列模拟（通用调度模板，可直接输出调度序列，时间 O(m log Σ)）
class SolutionHeap:
    def leastInterval(self, tasks: List[str], n: int) -> int:
        h = [-c for c in Counter(tasks).values()]
        heapq.heapify(h)
        cooldown = deque()  # (解冻时刻, 剩余次数的相反数)
        time = 0
        while h or cooldown:
            # 无可执行任务时，直接快进到最早解冻时刻
            if not h:
                time = cooldown[0][0]
            while cooldown and cooldown[0][0] <= time:
                heapq.heappush(h, cooldown.popleft()[1])
            remain = heapq.heappop(h) + 1
            time += 1
            if remain < 0:
                cooldown.append((time + n, remain))
        return time
