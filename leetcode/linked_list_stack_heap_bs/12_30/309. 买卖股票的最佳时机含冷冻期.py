"""
309. 买卖股票的最佳时机含冷冻期
中等
给定一个整数数组 prices，其中第 prices[i] 表示第 i 天的股票价格 。

设计一个算法计算出最大利润。在满足以下约束条件下，你可以尽可能地完成更多的交易（多次买卖一支股票）:
- 卖出股票后，你无法在第二天买入股票 (即冷冻期为 1 天)。

注意：你不能同时参与多笔交易（你必须在再次购买前出售掉之前的股票）。

示例 1:
输入: prices = [1,2,3,0,2]
输出: 3
解释: 对应的交易状态为: [买入, 卖出, 冷冻期, 买入, 卖出]

示例 2:
输入: prices = [1]
输出: 0

提示：
1 <= prices.length <= 5000
0 <= prices[i] <= 1000
"""

from typing import List


# 解法一：三状态滚动状态机 DP（hold 持股 / sold 今日卖出进入冷冻 / rest 空仓可买，时间 O(n)，空间 O(1)）
class Solution:
    def maxProfit(self, prices: List[int]) -> int:
        hold = float("-inf")
        sold = 0
        rest = 0
        for p in prices:
            hold, sold, rest = (
                max(hold, rest - p),  # 继续持股，或从非冷冻空仓买入
                hold + p,             # 今日卖出，明日进入冷冻
                max(rest, sold),      # 继续空仓，或昨日卖出今日解冻
            )
        return max(sold, rest)


# 解法二：显式三维状态表 DP（便于直观推导与推广到“冷冻期为 k 天”，时间 O(n)，空间 O(n)）
class SolutionArray:
    def maxProfit(self, prices: List[int]) -> int:
        n = len(prices)
        hold = [0] * n
        sold = [0] * n
        rest = [0] * n
        hold[0] = -prices[0]

        for i in range(1, n):
            hold[i] = max(hold[i - 1], rest[i - 1] - prices[i])
            sold[i] = hold[i - 1] + prices[i]
            rest[i] = max(rest[i - 1], sold[i - 1])
        return max(sold[-1], rest[-1])
