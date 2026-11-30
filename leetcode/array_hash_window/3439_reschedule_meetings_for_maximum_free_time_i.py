"""_summary_
3439. 重新安排会议得到最多空余时间 I
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个整数 eventTime 表示一个活动的总时长，这个活动开始于 t = 0 ，结束于 t = eventTime 。

同时给你两个长度为 n 的整数数组 startTime 和 endTime 。它们表示这次活动中 n 个时间 没有重叠 的会议，其中第 i 个会议的时间为 [startTime[i], endTime[i]] 。

你可以重新安排 至多 k 个会议，安排的规则是将会议时间平移，且保持原来的 会议时长 ，你的目的是移动会议后 最大化 相邻两个会议之间的 最长 连续空余时间。

移动前后所有会议之间的 相对 顺序需要保持不变，而且会议时间也需要保持互不重叠。

请你返回重新安排会议以后，可以得到的 最大 空余时间。

注意，会议 不能 安排到整个活动的时间以外。

 

示例 1：

输入：eventTime = 5, k = 1, startTime = [1,3], endTime = [2,5]

输出：2

解释：



将 [1, 2] 的会议安排到 [2, 3] ，得到空余时间 [0, 2] 。

示例 2：

输入：eventTime = 10, k = 1, startTime = [0,2,9], endTime = [1,4,10]

输出：6

解释：



将 [2, 4] 的会议安排到 [1, 3] ，得到空余时间 [3, 9] 。

示例 3：

输入：eventTime = 5, k = 2, startTime = [0,1,2,3,4], endTime = [1,2,3,4,5]

输出：0

解释：

活动中的所有时间都被会议安排满了。
"""
class Solution:
    def maxFreeTime(self, eventTime: int, k: int, startTime: List[int], endTime: List[int]) -> int:
        #思路 贪心? 先移出interval最大的 依次类推
        n = len(startTime)
        intervals = [0] * (n+1)
        intervals[0] = startTime[0] 
        i = 1
        for start, end in zip(startTime[1:], endTime[:n]):
            intervals[i] = start - end
            i += 1
        intervals[n] = eventTime - endTime[n - 1]

        #然后对intervals进行求k+1长度窗口的 求和
        max_time = 0
        total_time = 0 
        if n <= k:
            for interval in intervals:
                total_time += interval
            return total_time
        
        for interval in intervals[:k+1]:
            total_time += interval
        max_time = total_time
        for out_i, in_i in zip(intervals[:n-k], intervals[k+1:]):
            total_time += in_i
            total_time -= out_i
            if total_time > max_time:
                max_time = total_time
        
        return max_time