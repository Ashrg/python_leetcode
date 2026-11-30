# python_leetcode

个人技术成长与求职准备主仓库，围绕 **算法刷题 (`leetcode`)**、**基础知识与八股 (`knowledge_base`)**、**项目实战与复盘 (`projects`)** 三个核心维度持续沉淀。

## 仓库结构

```text
python_leetcode/
├── README.md
├── .gitignore
├── leetcode/                          # 算法题解与编码训练（按专题组织）
│   ├── array_hash_window/             # 数组、哈希表、双指针、滑动窗口
│   ├── linked_list_stack_heap_bs/     # 链表、栈、堆、二分查找
│   ├── tree_backtracking/             # 二叉树、递归、回溯
│   ├── graph_greedy_dp_design/        # 图论、贪心、动态规划、数据结构设计
│   ├── extra/                         # 补充练习题解
│   ├── engineering_coding/            # 工程化手写题（待补充）
│   └── acm_practice/                  # ACM 输入输出模式练习（待补充）
├── knowledge_base/                    # 技术八股与系统设计笔记（待补充）
│   ├── cs_basics/                     # 计算机网络、操作系统
│   ├── python_backend/                # Python 底层、后端框架、数据库与缓存
│   ├── frontend_fullstack/            # JS/TS、React/Next.js、浏览器与安全
│   ├── ai_agent_llm/                  # LLM、RAG、Agent 工作流与评测
│   ├── system_design/                 # 高并发、限流熔断、异步架构设计
│   └── interview_prep/                # 简历项目复盘与高频问答
├── projects/                          # 项目源码与架构复盘（待补充）
└── archive/                           # 历史进度备份归档
```

---

## 1. 算法刷题 (`leetcode/`)

当前已归档 **21** 道 Python 题解（均采用统一头部注释与 `snake_case` 命名）：

| 专题目录 | 题数 |
| :--- | :---: |
| `array_hash_window/`（数组 / 哈希 / 双指针 / 滑窗） | 6 |
| `linked_list_stack_heap_bs/`（链表 / 栈 / 堆 / 二分） | 6 |
| `tree_backtracking/`（二叉树 / 回溯） | 3 |
| `graph_greedy_dp_design/`（图论 / 贪心 / DP / 设计） | 4 |
| `extra/`（补充练习） | 2 |
| `engineering_coding/`、`acm_practice/` | 0 |

### 题解索引

#### `array_hash_window`（6 题）
| 题号 | 题目 | 标签 | 源码 |
| :---: | :--- | :--- | :--- |
| 1 | 两数之和 | 数组、哈希表 | [0001_two_sum.py](./leetcode/array_hash_window/0001_two_sum.py) |
| 3 | 无重复字符的最长子串 | 哈希表、字符串、滑动窗口 | [0003_longest_substring_without_repeating_characters.py](./leetcode/array_hash_window/0003_longest_substring_without_repeating_characters.py) |
| 11 | 盛最多水的容器 | 数组、双指针 | [0011_container_with_most_water.py](./leetcode/array_hash_window/0011_container_with_most_water.py) |
| 15 | 三数之和 | 数组、双指针、排序 | [0015_three_sum.py](./leetcode/array_hash_window/0015_three_sum.py) |
| 283 | 移动零 | 数组、双指针 | [0283_move_zeroes.py](./leetcode/array_hash_window/0283_move_zeroes.py) |
| 1456 | 定长子串中元音的最大数目 | 字符串、滑动窗口 | [1456_maximum_number_of_vowels_in_a_substring_of_given_length.py](./leetcode/array_hash_window/1456_maximum_number_of_vowels_in_a_substring_of_given_length.py) |

#### `linked_list_stack_heap_bs`（6 题）
| 题号 | 题目 | 标签 | 源码 |
| :---: | :--- | :--- | :--- |
| 2 | 两数相加 | 链表、数学 | [0002_add_two_numbers.py](./leetcode/linked_list_stack_heap_bs/0002_add_two_numbers.py) |
| 19 | 删除链表的倒数第 N 个结点 | 链表、双指针 | [0019_remove_nth_node_from_end_of_list.py](./leetcode/linked_list_stack_heap_bs/0019_remove_nth_node_from_end_of_list.py) |
| 20 | 有效的括号 | 栈、字符串 | [0020_valid_parentheses.py](./leetcode/linked_list_stack_heap_bs/0020_valid_parentheses.py) |
| 21 | 合并两个有序链表 | 链表、递归 | [0021_merge_two_sorted_lists.py](./leetcode/linked_list_stack_heap_bs/0021_merge_two_sorted_lists.py) |
| 34 | 在排序数组中查找元素的第一个和最后一个位置 | 数组、二分查找 | [0034_find_first_and_last_position_of_element_in_sorted_array.py](./leetcode/linked_list_stack_heap_bs/0034_find_first_and_last_position_of_element_in_sorted_array.py) |
| 35 | 搜索插入位置 | 数组、二分查找 | [0035_search_insert_position.py](./leetcode/linked_list_stack_heap_bs/0035_search_insert_position.py) |

#### `tree_backtracking`（3 题）
| 题号 | 题目 | 标签 | 源码 |
| :---: | :--- | :--- | :--- |
| 94 | 二叉树的中序遍历 | 树、二叉树、深度优先搜索 | [0094_binary_tree_inorder_traversal.py](./leetcode/tree_backtracking/0094_binary_tree_inorder_traversal.py) |
| 101 | 对称二叉树 | 树、DFS、BFS、二叉树 | [0101_symmetric_tree.py](./leetcode/tree_backtracking/0101_symmetric_tree.py) |
| 104 | 二叉树的最大深度 | 树、二叉树、DFS、BFS | [0104_maximum_depth_of_binary_tree.py](./leetcode/tree_backtracking/0104_maximum_depth_of_binary_tree.py) |

#### `graph_greedy_dp_design`（4 题）
| 题号 | 题目 | 标签 | 源码 |
| :---: | :--- | :--- | :--- |
| 5 | 最长回文子串 | 双指针、字符串、动态规划 | [0005_longest_palindromic_substring.py](./leetcode/graph_greedy_dp_design/0005_longest_palindromic_substring.py) |
| 53 | 最大子数组和 | 数组、动态规划 | [0053_maximum_subarray.py](./leetcode/graph_greedy_dp_design/0053_maximum_subarray.py) |
| 70 | 爬楼梯 | 记忆化搜索、数学、动态规划 | [0070_climbing_stairs.py](./leetcode/graph_greedy_dp_design/0070_climbing_stairs.py) |
| 121 | 买卖股票的最佳时机 | 数组、动态规划 | [0121_best_time_to_buy_and_sell_stock.py](./leetcode/graph_greedy_dp_design/0121_best_time_to_buy_and_sell_stock.py) |

#### `extra`（2 题）
| 题号 | 题目 | 标签 | 源码 |
| :---: | :--- | :--- | :--- |
| 118 | 杨辉三角 | 数组、数学、动态规划 | [0118_pascals_triangle.py](./leetcode/extra/0118_pascals_triangle.py) |
| 136 | 只出现一次的数字 | 位运算、数组 | [0136_single_number.py](./leetcode/extra/0136_single_number.py) |

---

## 2. 技术八股 (`knowledge_base/`)

已完成目录初始化，后续将按以下专题逐步补充：
- `cs_basics/`：计算机网络、操作系统
- `python_backend/`：Python 底层原理、后端框架、MySQL、Redis
- `frontend_fullstack/`：JavaScript / TypeScript、React / Next.js、浏览器与 Web 安全
- `ai_agent_llm/`：RAG、Function Calling、Agent 工作流与评测
- `system_design/`：高并发架构、限流熔断、异步任务队列
- `interview_prep/`：项目深挖与高频问答整理

---

## 3. 项目实战 (`projects/`)

已完成目录初始化，后续用于存放轻量练手项目源码以及大型独立项目的架构图、核心难点复盘与仓库链接。
