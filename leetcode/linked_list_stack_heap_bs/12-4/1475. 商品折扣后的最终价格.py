""" 
1475. 商品折扣后的最终价格
已解答
简单
相关标签
premium lock icon
相关企业
提示
给你一个数组 prices ，其中 prices[i] 是商店里第 i 件商品的价格。

商店里正在进行促销活动，如果你要买第 i 件商品，那么你可以得到与 prices[j] 相等的折扣，其中 j 是满足 j > i 且 prices[j] <= prices[i] 的 最小下标 ，如果没有满足条件的 j ，你将没有任何折扣。

请你返回一个数组，数组中第 i 个元素是折扣后你购买商品 i 最终需要支付的价格。

 

示例 1：

输入：prices = [8,4,6,2,3]
输出：[4,2,4,2,3]
解释：
商品 0 的价格为 price[0]=8 ，你将得到 prices[1]=4 的折扣，所以最终价格为 8 - 4 = 4 。
商品 1 的价格为 price[1]=4 ，你将得到 prices[3]=2 的折扣，所以最终价格为 4 - 2 = 2 。
商品 2 的价格为 price[2]=6 ，你将得到 prices[3]=2 的折扣，所以最终价格为 6 - 2 = 4 。
商品 3 和 4 都没有折扣。
示例 2：

输入：prices = [1,2,3,4,5]
输出：[1,2,3,4,5]
解释：在这个例子中，所有商品都没有折扣。
示例 3：

输入：prices = [10,1,1,6]
输出：[9,0,1,6]

"""

class Solution:
    def finalPrices(self, prices: list[int]) -> list[int]:
        def right_smaller(nums):
            n = len(nums)
            right = [n]*n 

            for i in range(n-2, -1, -1):
                j = i + 1
                while j < n and nums[j] > nums[i]:
                    j = right[j]
                right[i] = j
            return right
        
        ans_list = right_smaller(prices)
        ans = prices
        n = len(prices)
        
        for i in range(n):
            if ans_list[i] < n:
                ans[i] = prices[i] - prices[ans_list[i]]
        return ans
    
#另一种解法:出栈结算视角单调栈 从左往右遍历，把还没找到折扣的商品下标先放进 st 里排队等着，每当遇到一个更便宜（或同价）的新价格 p 时，就回头给栈里所有“能享受到这个折扣”的商品批量结算。
class Solution:
    def finalPrices(self, prices: list[int]) -> list[int]:
        st = []  # todolist
        for i, p in enumerate(prices):  
            while st and prices[st[-1]] >= p:
                prices[st.pop()] -= p  # p 是栈顶的折扣值
            st.append(i)
        return prices

