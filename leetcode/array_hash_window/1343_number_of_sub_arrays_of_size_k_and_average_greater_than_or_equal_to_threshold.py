# 1343. 大小为 K 且平均值大于等于阈值的子数组数目
# 链接：https://leetcode.cn/problems/number-of-sub-arrays-of-size-k-and-average-greater-than-or-equal-to-threshold/description/
# 难度：中等
# 标签：数组、滑动窗口
# 日期：2026-12-01
#
# 给你一个整数数组 arr 和两个整数 k 和 threshold 。
# 请你返回长度为 k 且平均值大于等于 threshold 的子数组数目。
#
# ### 示例
#
# - 输入：`arr = [2,2,2,2,5,5,5,8], k = 3, threshold = 4`，输出：`3`
#   （子数组 `[2,5,5]`, `[5,5,5]` 和 `[5,5,8]` 的平均值分别为 4, 5 和 6，均大于等于 4）
# - 输入：`arr = [11,13,17,23,29,31,7,5,2,3], k = 3, threshold = 5`，输出：`6`
#
# ### 提示
#
# - `1 <= arr.length <= 10^5`
# - `1 <= arr[i] <= 10^4`
# - `1 <= k <= arr.length`
# - `0 <= threshold <= 10^4`


class Solution:
    def numOfSubarrays(self, arr: list[int], k: int, threshold: int) -> int:
        length = len(arr)
        count = 0
        add = 0
        to_compare = k * threshold

        if length < k:
            return 0

        for num in arr[:k]:
            add = add + num

        if add >= to_compare:
            count += 1

        if length == k:
            return count

        # 利用zip进行迭代 结构代码都更清晰
        for out_c, in_c in zip(arr, arr[k:]):
            add = add + in_c
            add = add - out_c
            if add >= to_compare:
                count += 1

        return count
