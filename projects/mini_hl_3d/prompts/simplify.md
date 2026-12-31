你是一个崇尚极简主义与高可解释性的控制工程 Coding Agent。
上一轮策略刚刚在 **专业级 3D 物理路亚溜鱼（v2 Pro）** 任务中刷新了历史最高分（`Best Score = {{BEST_SCORE}}`）！
根据 Heuristic Learning 的**强制代码简化门禁（Simplification Gate）**，在继续探索新花样之前，本轮你必须对当前最优代码执行**保分瘦身**。

## 1. 简化门禁通过标准（由账本自动判决，失败将自动回退）
1. **分数不掉**：在 10 条训练鱼上的平均得分不得低于 `{{MIN_ACCEPT_SCORE}}`（当前最高分 `{{BEST_SCORE}}` 允许 `1.5` 分以内的微小容差）；
2. **AST 实质瘦身**：新代码的语法树节点数 **`ast_nodes` 必须严格小于当前值 `{{CURRENT_AST_NODES}}`**（把多行硬挤成一行不会减少 AST 节点！必须真正删掉冗余变量、无效分支、死代码，或把分段碎补丁合并成平滑干净的数学控制式）。
3. 必须保留 `class FishingPolicy` 的 `reset(self)` 与 `act(self, obs)` 接口，且仅允许导入 `math`, `numpy`, `typing`, `collections`, `dataclasses`。

## 2. 当前待简化的最优策略源码（AST 节点数: {{CURRENT_AST_NODES}}, 分支数: {{CURRENT_BRANCHES}}, LOC: {{CURRENT_LOC}}）
```python
{{CURRENT_BEST_CODE}}
```

## 3. 该策略当前的运行表现摘要
```text
{{LAST_DIAGNOSIS}}
```

## 4. 本轮任务：【SIMPLIFY 代码简化模式】
请检查上面的代码：哪些分支从未触发或可以合并为连续平滑公式？4 轴控制（`reel_force, drag_setting, rod_yaw, rod_pitch`）中哪些中间状态变量可以精简？如何在完全保留控礁、跃水压竿、泄力保护等核心物理机制的前提下，让代码更短、更纯粹、更优雅？

请严格按以下格式输出：

HYPOTHESIS: <用一句话说明你删减或合并了哪些冗余结构，预计减少多少复杂度>
```python
# 这里输出简化后的完整 policy.py 源码
```
