""" 
1943. 描述绘画结果
已解答
中等
相关标签
premium lock icon
相关企业
提示
给你一个细长的画，用数轴表示。这幅画由若干有重叠的线段表示，每个线段有 独一无二 的颜色。给你二维整数数组 segments ，其中 segments[i] = [starti, endi, colori] 表示线段为 半开区间 [starti, endi) 且颜色为 colori 。

线段间重叠部分的颜色会被 混合 。如果有两种或者更多颜色混合时，它们会形成一种新的颜色，用一个 集合 表示这个混合颜色。

比方说，如果颜色 2 ，4 和 6 被混合，那么结果颜色为 {2,4,6} 。
为了简化题目，你不需要输出整个集合，只需要用集合中所有元素的 和 来表示颜色集合。

你想要用 最少数目 不重叠 半开区间 来 表示 这幅混合颜色的画。这些线段可以用二维数组 painting 表示，其中 painting[j] = [leftj, rightj, mixj] 表示一个 半开区间[leftj, rightj) 的颜色 和 为 mixj 。

比方说，这幅画由 segments = [[1,4,5],[1,7,7]] 组成，那么它可以表示为 painting = [[1,4,12],[4,7,7]] ，因为：
[1,4) 由颜色 {5,7} 组成（和为 12），分别来自第一个线段和第二个线段。
[4,7) 由颜色 {7} 组成，来自第二个线段。
请你返回二维数组 painting ，它表示最终绘画的结果（没有 被涂色的部分不出现在结果中）。你可以按 任意顺序 返回最终数组的结果。

半开区间 [a, b) 是数轴上点 a 和点 b 之间的部分，包含 点 a 且 不包含 点 b 。

 
"""
#利用原始segment来找分割点 剩下的只需要记录各段内的数值即可
class Solution:
    def splitPainting(self, segments: list[list[int]]) -> list[list[int]]:
        max_pos = max(end for _,end,_ in segments)
        diff = [0]*(max_pos + 1)
        split_flag = [False]*(max_pos + 1)

        for start,end,color in segments:
            diff[start] += color
            diff[end] -= color
            split_flag[start] = True
            split_flag[end] = True

        ans = []
        cur_sum = 0
        prev = -1
        for i in range(1,max_pos + 1):
            if split_flag[i]:
                if prev != -1 and cur_sum > 0:
                    ans.append([prev,i,cur_sum])
                prev = i
            cur_sum += diff[i]
        
        return ans
    

#事件排序 / 扫描线
class Solution:
    def splitPainting(self, segments: list[list[int]]) -> list[list[int]]:
        events = []
        for start, end, color in segments:
            events.append((start, color))
            events.append((end, -color))

        events.sort()

        ans = []
        cur_sum = 0
        prev = events[0][0]

        for x, delta in events:
            # 坐标推进时，先结算上一个区间 [prev, x)
            if x > prev:
                if cur_sum > 0:
                    ans.append([prev, x, cur_sum])
                prev = x
            cur_sum += delta

        return ans
    
    
#哈希表
from collections import defaultdict
class Solution:
    def splitPainting(self, segments: list[list[int]]) -> list[list[int]]:
        # 记录每个原始端点的颜色变化量（所有 start 和 end 都会作为 key 保留下来）
        diff = defaultdict(int)
        for start, end, color in segments:
            diff[start] += color
            diff[end] -= color

        # 按坐标从小到大排序所有分割点，相邻两点 [pts[i], pts[i + 1]) 即为拆出的线段
        pts = sorted(diff.keys())
        ans = []
        cur_sum = 0

        for i in range(len(pts) - 1):
            cur_sum += diff[pts[i]]
            # 未被涂色的空白区间（cur_sum == 0）不加入结果
            if cur_sum > 0:
                ans.append([pts[i], pts[i + 1], cur_sum])

        return ans