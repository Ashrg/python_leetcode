# 今日算法与数据结构学习总结

> **核心主题**：哈希表与集合基础 $\rightarrow$ 差分数组（正向/逆向） $\rightarrow$ 区间合并与贪心优化

---

## 一、 哈希表（`dict` / `Map`）与集合（`set`）基础

### 1. 集合求和与元素统计
* **数值求和**：当集合元素全为数字时，可直接求和（注意 `set` 会自动去重）：
  ```python
  nums = {1, 2, 2, 3}  # 实际存储 {1, 2, 3}
  total = sum(nums)     # 结果为 6
  ```
* **统计覆盖点数**：若将坐标点存入 `set` 进行去重统计，应求元素个数 `len(seen)`，而非坐标之和 `sum(seen)`。

### 2. 哈希表的初始化写法（以 Python 为例）
* **空哈希表 / 空集合**：
  ```python
  empty_map = {}      # 空字典（哈希表）
  empty_set = set()   # 空集合（切记不能用 {}，{} 默认是空字典）
  ```
* **创建键为 `1~100`、初始值为 `0` 的哈希表**：
  ```python
  # 方法一：字典推导式（最推荐）
  hash_map = {i: 0 for i in range(1, 101)}

  # 方法二：dict.fromkeys()
  hash_map = dict.fromkeys(range(1, 101), 0)
  ```
  > **工程/刷题提示**：若键是连续的小范围整数（如 `1~100`），直接开定长数组 `[0] * 101` 通常比哈希表存取更快、内存更省。

---

## 二、 差分数组（Difference Array）核心思维

### 1. 本质理解：“懒惰标记”（延迟累加）
面对**批量区间增减**操作，不需要在每次修改时逐个遍历区间元素，只需在区间边界插两面“旗子”做记号，最后通过**前缀和（`itertools.accumulate`）**从左到右扫描兑现：
* **开启记号（开水龙头）**：`diff[L] += val`，让从 `L` 开始往后的所有位置在累加时自动继承 `val`。
* **取消记号（关水龙头）**：在刚离开区间的位置减去 `val`，防止增量污染区间外的元素。

### 2. 闭区间 vs 半开区间 防错口诀

| 区间类型 | 典型场景 | 开启记号 | 取消记号 |
| :--- | :--- | :--- | :--- |
| **闭区间 `[L, R]`**（包含 `R`） | 订航班、停车覆盖、路灯照明 | `diff[L] += val` | **`diff[R + 1] -= val`**（离开 `R` 才取消） |
| **半开区间 `[L, R)`**（不含 `R`） | 公交/拼车（在 `R` 站下车） | `diff[L] += val` | **`diff[R] -= val`**（到达 `R` 站即取消） |

### 3. 空间优化技巧：坐标偏移（Offset）
当数据范围集中在某一段大数值区间（如年份 `1900 ~ 2000`）时，统一减去基准偏移量 `offset = 1900`，即可把数组长度从 `2002` 压缩至 `102`，返回答案时再加上 `offset` 还原即可。

### 4. 差分数组的两种应用方向

| 应用方向 | 题目特征 | 核心操作流程 |
| :--- | :--- | :--- |
| **正向差分** | 给你一堆 `[L, R, val]` 的**区间修改**，求最终状态 | 开空 `diff` $\rightarrow$ 修改两端边界 $\rightarrow$ `accumulate(diff)` 还原每个点的值 |
| **逆向差分** | 给你一个初始数组，允许做**区间加减**，求达成目标的最小代价 | 先构造原数组的 `diff` $\rightarrow$ 把复杂的“区间加法”转化为修改 `diff` 两端的“单点操作” |

---

## 三、 经典例题与模板复盘

### 1. LeetCode 2848：与车相交的点（正向差分入门）
* **思路**：每辆车 `[start, end]` 在 `diff[start] += 1`、`diff[end + 1] -= 1`，最后统计前缀和大于 `0` 的点数（利用 Python 中 `True == 1, False == 0` 直接求和）。
* **模板代码**：
  ```python
  class Solution:
      def numberOfPoints(self, nums: List[List[int]]) -> int:
          max_end = max(end for _, end in nums)
          diff = [0] * (max_end + 2)
          for start, end in nums:
              diff[start] += 1
              diff[end + 1] -= 1
          return sum(s > 0 for s in accumulate(diff))
  ```
* **查找前缀和最大值及最小角标**：
  ```python
  # 严格大于 > 保证返回首次出现的最小下标，额外空间 O(1)
  max_idx, max_val = max(enumerate(accumulate(diff)), key=lambda x: x[1])
  ```

### 2. LeetCode 1109：航班预订统计（带坐标偏移的差分）
* **思路**：航班号为 `1 ~ n`（1-based），转为 0-based 下标后，起点为 `first - 1`，终点的下一位 `(last - 1) + 1` 恰好为 `last`。
* **模板代码**：
  ```python
  class Solution:
      def corpFlightBookings(self, bookings: List[List[int]], n: int) -> List[int]:
          diff = [0] * (n + 1)
          for first, last, seats in bookings:
              diff[first - 1] += seats
              diff[last] -= seats
          return list(accumulate(diff))[:n]
  ```

### 3. 3914：使数组非递减需要的最小累计值（逆向差分思维）
* **思路**：原数组非递减等价于相邻差值 `diff[i] = nums[i] - nums[i - 1] >= 0`。每次遇到 `diff[i] < 0`，直接选择后缀子数组 `[i, n - 1]` 加上 `x = -diff[i]`，右端点延伸至末尾可消除 `diff[r + 1] -= x` 的副作用。
* **代码实现**：
  ```python
  class Solution:
      def minOperations(self, nums: List[int]) -> int:
          return sum(max(0, nums[i - 1] - nums[i]) for i in range(1, len(nums)))
  ```

### 4. 3964：照亮道路的最少灯泡数（差分 + 贪心 / $O(1)$ 双向扫描）
* **思路一（差分 + 贪心，$O(n)$ 空间）**：
  1. 用差分数组标记每个正常灯泡 `[max(0, i - v), min(n - 1, i + v)]` 的照明范围并求前缀和。
  2. 从左向右贪心扫描：遇到亮着的跳过（`i += 1`）；遇到黑格子 `i`，将额外灯泡放在 `i + 1`，可同时覆盖 `i, i + 1, i + 2`，直接跳 3 格（`i += 3`）。
* **思路二（双向边界扫描 + 原地负号编码，$O(1)$ 空间）**：
  * 从左向右维护最远右边界 `reach_r`，从右向左维护最远左边界 `reach_l`；利用 `lights[i] = -v - 1` 原地标记已照亮状态并保留原值信息，最后贪心跳 3 格统计。

---

## 四、 区间问题三大解法复杂度对比

设 $n$ 为区间/操作数量，$M$ 为数轴最大坐标范围：

| 解法 | 时间复杂度 | 空间复杂度 | 适用场景与局限 |
| :--- | :--- | :--- | :--- |
| **1. 暴力遍历 / 哈希标记** | $O(n \cdot M)$ | $O(M)$ | 仅适合 $n, M \le 10^3$ 的极小数据规模 |
| **2. 差分数组 + 前缀和** | **$O(n + M)$** | $O(M)$ | 适合 $n$ 很大但坐标范围 $M \le 10^6$ 的场景，支持统计重叠次数 |
| **3. 排序 + 区间合并** | **$O(n \log n)$** | $O(\log n)$ | 完全不依赖坐标大小 $M$，坐标大到 $10^9$ 时依然轻松通过 |

> **区间合并核心要点**：按起点升序排序后，若 `start <= cur_end`，更新右边界时必须取 **`cur_end = max(cur_end, end)`**，防止大区间包住小区间时右边界缩水。