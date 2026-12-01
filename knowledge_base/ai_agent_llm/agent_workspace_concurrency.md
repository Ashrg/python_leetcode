# AI Agent 工作区并发控制与多会话文件调度笔记

> **主题**：从工具层 Stale-Read 防护到 Git Worktree 物理隔离，及 Multi-Agent 并发调度基础。

---

## 一、并发写入的三大典型问题

| 问题名称 | 发生机制 | 常见表现 |
| :--- | :--- | :--- |
| **Lost Update（丢失更新）** | A 与 B 基于同一旧版本 v1 各自修改并整文件写回 | 后写者直接覆盖先写者改动，且程序**零报错** |
| **TOCTOU 竞态**（Check-Then-Use） | A 与 B 在极短窗口内同时检查“未过期”并都放行写入 | 仅靠无锁校验依然会在毫秒级并发下互相覆盖 |
| **Torn Read（半截读 / 写穿）** | A 用非原子 `open("w")` 清空重写到一半时，B 并发读取或同时写入 | 读到半截断尾文件或 JSON 写穿（如 Claude Code `#18998` `~/.claude.json` Unexpected EOF） |

---

## 二、工具层防护机制（Stale-Read + 短锁 + 原子替换）

### 1. Read-before-Write（先读再写）
- **目的**：防止带长期记忆/历史检索的 Agent 凭旧记忆跳过读取直接整文件覆写。
- **规则**：对已存在文件，当前会话未读取过则拒绝写入（新建文件或显式 `force_overwrite=True` 除外）。

### 2. SHA-256 乐观锁（CAS, Compare-and-Swap）
- **读时**：`path.read_bytes()` 直接对原始字节算 SHA-256 存入会话内存 `seen_hashes`（避开 `read_text()` 隐式转换 `\r\n` 导致哈希偏差），再 `.decode("utf-8")` 返回；10KB 文件算 SHA 仅约 `0.01ms`。
- **写前**：现场重算磁盘真实字节的 SHA 与 `seen_hashes` 比对；不一致则拒写，且**冲突时不更新 `seen_hashes`**，强制模型重新读取合并。
- **ACI 透明化设计**：不让 LLM 手传 64 位 SHA 参数，避免高频读写费 Token 与抄错出错。

### 3. 跨进程短锁（`fcntl.flock`）
- **定位**：macOS/Linux 内置系统级锁（Windows 可用跨平台库 `filelock`）。
- **常用参数**：`LOCK_EX`（排他写锁）、`LOCK_UN`（解锁）、`LOCK_SH`（共享读锁）、`LOCK_NB`（非阻塞）。
- **关键特性**：
  1. **内核内存态托管**：进程崩溃或 `kill -9` 强杀后内核自动回收句柄并释放锁，不会永久死锁；
  2. **劝告锁（Advisory Lock）**：只拦遵守同一锁协议的工具调用，拦不住不走锁的外部程序或 Bash 脚本；
  3. **独立 `.lock` 放 `/tmp`**：用目标文件绝对路径的哈希命名（区分于内容 SHA）；不污染项目目录，且避免新建场景与未来 `os.replace` 替换改变目标 **inode** 导致锁失效。

### 4. 原子替换（Crash Safety & 防半截读）
- **写法**：在目标文件**同目录**创建临时文件 `tempfile.mkstemp(dir=path.parent)` 写满并刷盘，再 `os.replace(tmp_name, path)` 瞬间切换目录指针（必须同分区才能保证原子性）。
- **收益**：崩溃不毁原文件；并发读只读到完整旧版或完整新版，消除 Torn Read。

---

## 三、Bash 脚本旁路的 4 条解决路径

工具层守卫只能拦住专用读写工具；若 Agent 拥有 Bash 工具可跑任意脚本写盘，有 4 条工程路径：

| 方案 | 实现方式 | 优势 | 局限性 |
| :--- | :--- | :--- | :--- |
| **1. 沙箱禁写** | Bash 仅限只读检索/跑测试（如 `sandbox-exec` / 只读挂载），写盘强制走专用工具 | 改造成本最低，适合轻量个人 Agent | 限制需要脚本批量改文件的场景 |
| **2. 目录副本隔离** | macOS APFS 写时复制克隆（`cp -c`）或 Docker / OverlayFS 隔离会话目录 | **不依赖 Git 仓库**，连运行环境一起隔离 | 需自建目录 diff 与合并逻辑 |
| **3. Git Worktree 隔离** | 每会话分配独立 `git worktree` + 独立分支，完结后串行过 Merge Gate | **行业主流**；复用原生三路合并、`diff3` 与回滚 | 依赖 Git；`.ipynb` 等大 JSON 易出大段行冲突 |
| **4. 业务层专用化** | 把高危整文件脚本（如重跑 `.ipynb`）封装为专用工具，只局部合并输出 | 彻底避免结构化文档行级冲突 | 只能覆盖提前封装的高频动作 |

---

## 四、Multi-Agent 调度与 Git 协作速查

### 1. 4 种主流调度拓扑
1. **主管-工人（Orchestrator-Worker）**：主管拆任务派给空白上下文的子 Agent，子 Agent 只回传简短结论 + 产物路径（**最可控，工业界首选**）。
2. **有状态图 / DAG 流水线（如 LangGraph）**：显式节点 + 条件边，支持 Checkpoint 断点续跑与人工审批。
3. **控制权移交（Handoff）**：前台按意图直接转接专科 Agent。
4. **共享黑板 / 群聊（Swarm）**：平级认领协同，最灵活但也最易无限扯皮烧 Token，需硬熔断。

### 2. Git 并发协作关键工具命令
- **工作区隔离**：`git worktree add -b <branch> <dir> <base>`（多目录共享 `.git` 对象库，互不切换彼此工作区）。
- **三路冲突增强**：`git config merge.conflictStyle diff3`（冲突块额外保留共同祖先 `||||||| base`，大幅提高 LLM 合并准确率）。
- **局部挑拣提交**：`git cherry-pick <commit_hash>`（只把另一分支某个已验证的 commit 应用到当前分支，丢弃失败尝试；注意避免后续整分支再 merge 造成历史重复）。
- **无工作区预检合并**：`git merge-tree --write-tree` + 串行文件锁做 Merge Gate，合入前跑 `py_compile` / `pytest` 拦截**语义冲突**。

---

## 五、主流开源 Coding Agent 对标（含出处）

| 项目 | 典型问题与 Issue | 解决机制 | 官方链接 |
| :--- | :--- | :--- | :--- |
| **Claude Code** | 同目录覆写；`~/.claude.json` 并发写截断（`#18998`/`#28847`）；外部修改触发 `File has been unexpectedly modified`（`#7443`/`#12805`） | 工具层 Stale-Read 拦截 + 官方 `--worktree` (`-w`) + 配置原子写盘 | [Worktrees Docs](https://code.claude.com/docs/en/worktrees) / [GitHub](https://github.com/anthropics/claude-code) |
| **OpenAI Codex** | 同工作区覆写与串味；并发 Git 抢锁 `.git/index.lock`（`#5034`/`#23661`）；并行服务抢端口/DB | CLI/Desktop Worktree 模式 + `.worktreeinclude` 环境同步 + `AGENTS.md` 边界 + 串行 Git 写 | [Codex Docs](https://developers.openai.com/codex) / [GitHub](https://github.com/openai/codex) |
| **Pi Agent** | 单会话并行 Tool Calls（`executeToolCallsParallel`）改同文件触发 TOCTOU 覆盖（`#2327`） | 内置 `withFileLock(absolutePath, fn)` 同路径串行；插件 `pi-edit-guard`（Hook + 同名覆盖 `edit`）做 Stale-Edit、参数修复、快照 `/undo`、死循环熔断 | [Issue #2327](https://github.com/earendil-works/pi/issues/2327) / [pi-edit-guard](https://github.com/jlrrequina/pi-edit-guard) |
