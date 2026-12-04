""" 
739. 每日温度
已解答
中等
相关标签
premium lock icon
相关企业
提示
给定一个整数数组 temperatures ，表示每天的温度，返回一个数组 answer ，其中 answer[i] 是指对于第 i 天，下一个更高温度出现在几天后。如果气温在这之后都不会升高，请在该位置用 0 来代替。

 

示例 1:

输入: temperatures = [73,74,75,71,69,72,76,73]
输出: [1,1,4,2,1,1,0,0]
示例 2:

输入: temperatures = [30,40,50,60]
输出: [1,1,1,0]
示例 3:

输入: temperatures = [30,60,90]
输出: [1,1,0]
 

提示：

1 <= temperatures.length <= 105
30 <= temperatures[i] <= 100
"""

#自己解法：构建st 操作出入栈
class Solution:
    def dailyTemperatures(self, temperatures: list[int]) -> list[int]:
        def right_greater(nums):
            n = len(nums)
            right = [0]*n 
            st = []

            for  i in range(n- 1, -1, -1):
                x = nums[i]

                while st and nums[st[-1]] <= x:
                    st.pop()
                if st:
                    right[i] = st[-1] - i
                st.append(i)

            return right

        ans = right_greater(temperatures)
        return ans
    
#性能更好的解法:隐式单调栈,直接把结果数组 left（或 right）当成了一条单向链表。执行 j = left[j] 的本质，就是在沿着当前隐式单调栈不断向下回溯，直接跨过中间所有比 nums[j] 小的数。
class Solution:
    def dailyTemperatures(self, temperatures: list[int]) -> list[int]:
        # 初始化answer全为0，然后对temperatures倒着计算，如果当前日比后一日小，当前日的answer就是1，否则当后一日的answer不为0时，设置比较日变量，比较日与当前日差距1+answer日，持续比较并累加到当前日的answer计数直至比比较日温度小或者比较日的answer为0时停止
        n = len(temperatures)
        ans = [0] * n                  # 唯一的 O(n) 开销，属于返回值
        T = temperatures
        for i in range(n - 2, -1, -1):
            ti = T[i]; j = i + 1
            if T[j] > ti:              # 快路径：明天更热，一次比较搞定
                ans[i] = 1
                continue
            while True:                # 走到这里已知 T[j] <= ti，不再重复比较
                a = ans[j]
                if a == 0:
                    break
                j += a
                if T[j] > ti:
                    ans[i] = j - i
                    break
        return ans