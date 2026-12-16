# 算法刷题总结：差分数组、扫描线与区间优化 DP

## 一、 核心题型与解题模板

### 1. 静态差分 + 贪心排序（LeetCode 1589：所有排列中的最大和）
* **核心思想**：区间查询频次统计与极值贪心分配。
* **实现要点**：
  * 利用差分数组 `diff` 在 $O(m)$ 内统计每个下标被查询覆盖的总次数，再通过前缀和还原频次数组。
  * 将频次数组与原数组 `nums` 分别升序排序，对应相乘累加（频次最高的位置放最大的数），注意取模防止溢出。

---

### 2. 差分视角下的线性贪心（LeetCode 1526：形成目标数组的子数组最少增加次数）
* **核心思想**：将“区间加 $1$”的操作转化为差分数组上的单点正增量累加。
* **实现要点**：
  * 每次子数组加 $1$，等价于在差分数组 `diff` 的左端点 $+1$、右端点 $+1$ 处 $-1$。
  * 只需统计所有相邻元素的正差值之和：
    $$\text{ans} = \text{target}[0] + \sum_{i=1}^{n-1} \max(0, \text{target}[i] - \text{target}[i-1])$$

---

### 3. 二分答案 vs 双指针懒加载差分（LeetCode 3356：零数组变换 II）

#### 解法 A：二分答案 + 多重剪枝（$O((n+m)\log m)$）
* **剪枝策略**：
  1. **全零特判**：`max(nums) == 0` 直接返回 `0`。
  2. **瓶颈定点剪枝**：锁定最大值下标 `max_idx`，仅累加覆盖 `max_idx` 的查询额度构建 `target_prefix`。若总额度不足 `max_val` 直接返回 `-1`；否则用 `bisect_left(target_prefix, max_val)` 收紧二分左边界。
  3. **全量预检剪枝**：提前执行 `if not check(m): return -1`，将无解样例从 $\log_2 m$ 次检查压缩为 $1$ 次秒退，并将二分右边界收紧为 `m`。

```python
from bisect import bisect_left
from typing import List


class Solution:
    def minZeroArray(self, nums: List[int], queries: List[List[int]]) -> int:
        n, m = len(nums), len(queries)
        max_val = max(nums)
        if max_val == 0:
            return 0

        max_idx = nums.index(max_val)
        target_prefix = [0] * (m + 1)
        for i, (l, r, val) in enumerate(queries):
            cover_val = val if l <= max_idx <= r else 0
            target_prefix[i + 1] = target_prefix[i] + cover_val

        # 第一层剪枝：单点瓶颈不满足
        if target_prefix[-1] < max_val:
            return -1

        def check(k: int) -> bool:
            diff = [0] * (n + 1)
            for l, r, val in queries[:k]:
                diff[l] += val
                diff[r + 1] -= val
            cur = 0
            for i in range(n):
                cur += diff[i]
                if cur < nums[i]:
                    return False
            return True

        # 第二层剪枝：全量查询仍不满足
        if not check(m):
            return -1

        left = bisect_left(target_prefix, max_val)
        right = m
        while left < right:
            mid = (left + right) // 2
            if check(mid):
                right = mid
            else:
                left = mid + 1
        return left
```

#### 解法 B：双指针 + 懒加载差分（$O(n + m)$）
* **思维切换（从“时间轴优先”到“空间轴优先”）**：
  * 不再猜测前 $k$ 个查询，而是沿数组下标 `i` 从左向右推进，维护滚动累加变量 `cur_sum`。
  * 当 `cur_sum < nums[i]` 时，按需向后拉取查询 `queries[k]`：
    * 若 $r < i$：该查询已过期，直接跳过。
    * 若 $l \le i \le r$：查询已跨过当前位置，直接补进 `cur_sum += val`，并在 `diff[r + 1] -= val` 埋下结束标记。
    * 若 $l > i$：查询在未来生效，按常规更新 `diff[l] += val` 与 `diff[r + 1] -= val`。

---

### 4. 离散化差分与扫描线（LeetCode 1943：描述绘画结果）
* **核心陷阱**：
  1. 不同颜色集合可能凑出相同的颜色和（如 $\{2,3\}$ 与 $\{5\}$），不能仅凭累加和相等就合并相邻区间。
  2. 某坐标点可能同时有线段结束与开始，导致差分净变化为 $0$，但依然属于合法分割点。
* **解题模板（事件排序扫描线，$O(N \log N)$）**：

```python
from typing import List


class Solution:
    def splitPainting(self, segments: List[List[int]]) -> List[List[int]]:
        events = []
        for start, end, color in segments:
            events.append((start, color))
            events.append((end, -color))
        events.sort()

        ans = []
        cur_sum = 0
        prev = events[0][0]
        for x, delta in events:
            if x > prev:
                if cur_sum > 0:
                    ans.append([prev, x, cur_sum])
                prev = x
            cur_sum += delta
        return ans
```

---

### 5. 动态规划去后效性与多维优化（LeetCode 2327：知道秘密的人数）

#### 破局核心：消除“后效性”
* **为何不能记总存量**：仅知道第 `i` 天的总知情人数，无法区分其中各人的入坑时间与剩余有效期，导致无法推算后续状态（有后效性）。
* **两种通用解决思路**：
  1. **抓增量**：定义 `dp[i]` 为第 `i` 天**新**知道秘密的人数，入坑日确定后，其传播区间 $[i+\text{delay}, i+\text{forget}-1]$ 随即锁死。
  2. **升维**：定义 `dp[i][j]` 为第 `i` 天恰好知道秘密 `j + 1` 天的人数，按资历分桶消除状态混杂。

#### 四种解法横向对比

| 解法 | 时间复杂度 | 空间复杂度 | 状态转移特征 | 适用场景 |
| :--- | :--- | :--- | :--- | :--- |
| **一维 DP + 差分（刷表法）** | $O(n)$ | $O(n)$ | 将 `dp[i]` 批量推向未来区间 $[i+\text{delay}, i+\text{forget}-1]$ | 影响范围向未来连续延伸的问题 |
| **一维 DP + 前缀和（填表法）** | $O(n)$ | $O(n)$ | 从过去区间 $[i-\text{forget}+1, i-\text{delay}]$ 拉取区间和 | 代码最简短，常规刷题首选 |
| **二维状态 DP（资历分桶）** | $O(n \cdot \text{forget})$ | $O(n \cdot \text{forget})$ | 每日整体右移一格，截取 $[\text{delay}, \text{forget}-1]$ 求和 | 状态最直观，适合作为推导跳板 |
| **双端队列滚动优化** | $O(n)$ | $O(\text{forget})$ | `wait_q`（酝酿区）与 `share_q`（传播区）传送带流转 | $n$ 极大（如 $10^7$）且窗口较小时 |

#### 代码参考：一维 DP + 差分刷表法

```python
class Solution:
    def peopleAwareOfSecret(self, n: int, delay: int, forget: int) -> int:
        MOD = 10**9 + 7
        dp = [0] * (n + 1)
        diff = [0] * (n + 1)

        dp[1] = 1
        share = 0
        for i in range(1, n + 1):
            share = (share + diff[i]) % MOD
            if i >= 2:
                dp[i] = share
            if i + delay <= n:
                diff[i + delay] = (diff[i + delay] + dp[i]) % MOD
            if i + forget <= n:
                diff[i + forget] = (diff[i + forget] - dp[i]) % MOD

        return sum(dp[n - forget + 1 : n + 1]) % MOD
```

---

## 二、 通用思维迁移口诀

1. **二分改双指针的信号**：当“二分答案 + `check(k)`”是从左到右单调遍历校验，且增大 `k` 只会让已校验位置的状态变得“更安全”（无负向破坏）时，可直接去掉二分，改用空间轴单向扫描 + 懒加载差分。
2. **闭区间与半开区间的二分边界**：若右边界设为 `m + 1`（虚拟哨兵），循环条件 `left < right` 会自然完成对 `m` 的最终检验；若设为 `m`（闭区间），则需在循环外额外检验或收紧前提。
3. **刷表差分 vs 填表前缀和**：当前状态影响**未来**一段连续区间时用**差分刷表**；当前状态依赖**过去**一段连续区间求和时用**前缀和填表**。