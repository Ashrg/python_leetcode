# 文件并发写入保护设计：基于 Read-before-Write 与 SHA-256 乐观锁的 `FileGuard` 实现

> **项目底座**：自研无框架 `React_Agent`（Python + 原生 OpenAI Function Calling + `Tool(ABC)` / Pydantic + 三层记忆系统：Token 阈值上下文压缩 / SQLite FTS5 & BGE 向量 RRF 混合检索 / `USER.md` 长期记忆）。
>
> **核心目标**：在不增加大模型认知负担、不引入第三方依赖的前提下，解决多会话并发写覆盖（Lost Update）与凭记忆盲写问题。

---

## 目录

- [一、问题发现：真实覆盖事故与现有代码缺陷](#一问题发现真实覆盖事故与现有代码缺陷)
- [二、解决思路与架构设计](#二解决思路与架构设计)
- [三、解决前后的流水线对比](#三解决前后的流水线对比)
- [四、实际操作、关键工程取舍与测试验证](#四实际操作关键工程取舍与测试验证)
- [五、行业主流 Agent 处理方式汇总（Claude Code / Codex / Pi）](#五行业主流-agent-处理方式汇总claude-code--codex--pi)
- [六、当前边界、Bash 旁路解法与演进路线](#六当前边界bash-旁路解法与演进路线)

---

## 一、问题发现：真实覆盖事故与现有代码缺陷

### 1. 真实事故复盘：`group_project` 21 秒窗口期静默覆盖

在 `group_project` 实际协作中，审计两个并行会话日志（`6e617ae0` 与 `331d75fe`）时，精准复现了一起精确到秒的 **跨会话静默覆盖（Lost Update）事故**（目标文件：`notebooks/group_project_draft.ipynb`，时间均为 `2026-11-24 +08:00`）：

```mermaid
sequenceDiagram
    autonumber
    participant SB as 会话 B (331d75fe)
    participant Disk as 磁盘文件 (group_project_draft.ipynb)
    participant SA as 会话 A (6e617ae0)

    Note over SB,SA: 初始状态：11 处图注均为未居中的 Figure k (记作 v1)

    SB->>Disk: 01:49:07 启动 run_nb_inproc.py，整文件读入内存 (v1)
    Note over SB: 后台顺序执行 34 个代码 Cell（耗时约 21 秒）

    SA->>Disk: 01:49:16 读取磁盘当前文件 (v1)
    SA->>Disk: 01:49:16–19 将全部 11 处图注改为居中格式并校验 OK (v2)

    Note over SB: 01:49:28 代码执行结束，仍持有 01:49:07 缓存的旧 Markdown
    SB->>Disk: 01:49:28 nbf.write(nb) 整文件写回磁盘 (v1 + 新图表)

    Note over Disk,SA: 结果：会话 A 刚写入的 11 处居中全部被静默清零，双方进程零报错！
```

> [!WARNING]
> **事故根因**：两个会话改的是完全不同的区块，只要执行链路是「先读整文件 → 耗时处理 → 无版本校验整文件写回」，就会发生静默覆盖；且两个会话互不可见，会话 A 事后甚至误判为编辑器缓存未刷新。

### 2. 映射到 `React_Agent` 旧代码的 3 个缺陷

| 缺陷类型                         | 旧版 `tools.py` 表现                                                                     | 实际后果                                                |
| :------------------------------- | :----------------------------------------------------------------------------------------- | :------------------------------------------------------ |
| **无状态裸覆盖**           | `ReadFile` 与 `WriteFile` 各自独立 `open()`，写盘前不校验磁盘文件是否已被改动        | 双会话各自读旧版后交替写入，触发典型 Lost Update        |
| **缺少 Read-before-Write** | 在带跨会话历史记忆的 Agent 中，新会话容易凭记忆跳过 `read_file` 直接调 `write_file`    | 整文件覆盖模式直接清空前序会话或用户手工编辑内容        |
| **无并发互斥与异常保护**   | 缺乏跨进程排队锁（`USER.md` 曾出现同一条目重复写 3 次）；`WriteFile` 无 `try/except` | 并发抢写乱序；目录缺失或权限报错会直接击穿 Agent 主循环 |

---

## 二、解决思路与架构设计

坚持 **「最小侵入 + 零第三方依赖 + 对大模型完全透明」** 原则：保留原有的单层 `Tool(ABC)` 外壳，在工具背后抽出一层共享守卫组件 **`FileGuard`**，通过依赖注入挂载到 `ReadFile` 与 `WriteFile` 之下。

### 1. 工具层依赖注入架构图

```mermaid
flowchart TD
    subgraph ModelLayer["模型调用层（对大模型完全透明）"]
        LLM["LLM 推理引擎<br>仅可见 read_file / write_file Schema<br>零新增工具 · 无需手传 SHA · 零额外 Token 开销"]
    end

    subgraph ToolLayer["工具接口层（保留单层 Tool ABC 门面）"]
        RF["ReadFile(Tool)<br>__init__(self, guard)<br>execute() → guard.read()"]
        WF["WriteFile(Tool)<br>__init__(self, guard)<br>execute() → guard.write()"]
    end

    subgraph GuardLayer["内部共享守卫层（FileGuard 单例）"]
        FG["FileGuard 共享状态与并发控制器<br>1. seen_hashes: dict (Path → sha256)<br>2. _lock_path_for(path) → 路径哈希锁<br>3. read(): 读字节算 SHA + 异常兜底<br>4. write(): flock 短锁 + Read-before-Write + SHA 比对"]
    end

    subgraph StorageLayer["操作系统与磁盘层"]
        LOCK["/tmp/react_agent_locks/path_hash.lock<br>跨进程排他文件锁 (fcntl.flock)"]
        DISK["本地磁盘目标文件<br>唯一共享真相源"]
    end

    LLM -->|"JSON Schema 工具调用"| RF
    LLM -->|"JSON Schema 工具调用"| WF
    RF -->|"注入同一实例"| FG
    WF -->|"注入同一实例"| FG
    FG -->|"毫秒级 LOCK_EX / LOCK_UN"| LOCK
    FG -->|"read_bytes() / write_text()"| DISK
```

**图例说明：**

- **蓝色/顶部层（模型层）**：大模型不知道 `FileGuard` 的存在，也不必记忆或传递 64 位 SHA 字符串。
- **工具门面层**：`ReadFile` 与 `WriteFile` 仍继承 `Tool(ABC)`，负责与大模型对接 Schema 与参数校验。
- **共享守卫层**：`FileGuard` 作为唯一共享账本与规则执行者，让“读”和“写”之间建立状态关联。

### 2. 三层核心防护机制

1. **Read-before-Write（先读再写约束）**：对磁盘上已存在的文件，当前会话必须先调用过 `read_file` 才允许写入；未读直接写一律拦截。
2. **SHA-256 乐观锁（CAS, Compare-and-Swap）**：`read()` 对原始字节计算 SHA-256 指纹记入 `seen_hashes`；`write()` 落盘前重算磁盘当前 SHA 与账本比对，不一致则拒绝覆盖，且**冲突时不刷新 `seen_hashes`**，逼迫模型先重读最新版本。
3. **跨进程短锁（`fcntl.flock`）**：将「重算磁盘实时 SHA → 比对 → 写入文件」包进系统级排他锁 `LOCK_EX`，在 `finally` 中释放 `LOCK_UN`，消除两个进程在同一毫秒同时通过 SHA 校验的 **TOCTOU 竞态窗口**。

---

## 三、解决前后的流水线对比

### 1. 改造前 vs 改造后执行流水线

```mermaid
flowchart LR
    subgraph Before["改造前：无保护裸写流水线"]
        direction LR
        B1["会话 A/B 各自 read_file(v1)"] --> B2["各自耗时思考/处理"]
        B2 --> B3["直接 open(w) 整文件覆写"]
        B3 --> B4["后写者静默覆盖先写者<br>(Lost Update · 零报错)"]
    end
```

```mermaid
flowchart LR
    subgraph After["改造后：FileGuard.write() 受控决策流水线"]
        direction LR
        A1["write_file(path, content)"] --> A2["open(lock_path) + flock(LOCK_EX)"]
        A2 --> A3{"目标文件已存在<br>且非强制覆写?"}
        A3 -->|"否 (新建/force)"| A6["mkdir + write_text 落盘"]
        A3 -->|"是 (修改已有)"| A4{"seen_hashes 中<br>有该路径指纹?"}
        A4 -->|"否 (未读先写)"| R1["拒绝写入：提示先调用 read_file"]
        A4 -->|"是 (已读过)"| A5{"磁盘实时 SHA =<br>expected SHA?"}
        A5 -->|"否 (已被修改)"| R2["返回写入冲突提示<br>(不更新 seen_hashes，逼模型重读合并)"]
        A5 -->|"是 (版本一致)"| A6
        A6 --> A7["更新 seen_hashes 为新 SHA"]
        R1 --> A8["finally: flock(LOCK_UN) 释放锁"]
        R2 --> A8
        A7 --> A8
    end
```

### 2. 双会话并发拦截与重读合并时序图

```mermaid
sequenceDiagram
    autonumber
    participant SA as 会话 A (guard_a)
    participant Lock as flock 排他短锁
    participant Disk as 磁盘文件 (doc.md)
    participant SB as 会话 B (guard_b)

    SA->>Disk: read_file() → 读到 v1，seen_hashes[doc] = sha(v1)
    SB->>Disk: read_file() → 读到 v1，seen_hashes[doc] = sha(v1)

    SA->>Lock: 申请 LOCK_EX（耗时几毫秒）
    SA->>Disk: 重算磁盘 SHA = sha(v1)，校验通过
    SA->>Disk: 写入 v2 (含 A 的修改)，更新 seen_hashes = sha(v2)
    SA->>Lock: finally 释放 LOCK_UN

    SB->>Lock: 申请 LOCK_EX（等 A 释放后进入）
    SB->>Disk: 重算磁盘实时 SHA = sha(v2) ≠ sha(v1)
    SB-->>SB: 拦截！返回写入冲突（不更新 seen_hashes）
    SB->>Lock: finally 释放 LOCK_UN

    Note over SB: 模型收到冲突诊断，重新调用 read_file() 获取 v2 合并 A+B 改动
    SB->>Disk: read_file() → 读到 v2，seen_hashes[doc] = sha(v2)
    SB->>Lock: 申请 LOCK_EX → 验签通过 → 写入 v3(A+B) → 释放 LOCK_UN
```

### 3. 改造前后核心维度对比

| 对比维度                 | 改造前                               | 改造后（`FileGuard`）                            |
| :----------------------- | :----------------------------------- | :------------------------------------------------- |
| **并发覆盖风险**   | 后写者直接覆盖先写者（Lost Update）  | **100% 拦截**（工具层写入零静默覆盖）        |
| **跨会话盲写风险** | 凭记忆直接 `write_file` 清空旧文件 | **Read-before-Write 强制拦截**，必先读盘     |
| **毫秒级并发竞态** | 无跨进程同步                         | **`fcntl.flock` 排他短锁**串行化验签与写盘 |
| **错误健壮性**     | 目录缺失/权限报错直接抛异常崩主循环  | 统一 `try/except` 转为友好错误字符串供模型自愈   |
| **大模型认知成本** | —                                   | **零新增工具、零额外参数负担**               |

---

## 四、实际操作、关键工程取舍与测试验证

### 1. 文件改动清单

| 文件                        | 变更类型                 | 核心内容                                                                                                                                                                         |
| :-------------------------- | :----------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `file_guard.py`           | **新增（~70 行）** | 实现普通类 `FileGuard`：`seen_hashes` 账本、`_sha256()`、`_lock_path_for()`、`read()`、`write()`                                                                     |
| `tools.py`                | **修改**           | 保留 `Tool(ABC)`；`ReadFile`/`WriteFile` 通过 `__init__(self, guard)` 委托给 `FileGuard`；`WriteFileParams` 新增 `force_overwrite: bool = False`；完善工具边界描述 |
| `main.py`                 | **修改**           | 实例化共享单例 `guard = FileGuard()` 并同时注入 `ReadFile(guard)` 与 `WriteFile(guard)`                                                                                    |
| `test/test_file_guard.py` | **新增**           | 构建双独立会话 `guard_a` / `guard_b` 验证 4 个核心并发与防错场景                                                                                                             |

### 2. 用到的 Python 标准库速查

| 标准库                 | 作用                                                                                                  |
| :--------------------- | :---------------------------------------------------------------------------------------------------- |
| `pathlib` (`Path`) | `.resolve()` 规范化绝对路径、目录自动创建（`mkdir(parents=True, exist_ok=True)`）、字节与文本读写 |
| `hashlib`            | 对文件字节和规范化路径字符串计算 SHA-256 指纹                                                         |
| `fcntl`              | macOS/Linux 系统级文件锁（`LOCK_EX` 排他锁、`LOCK_UN` 解锁）                                      |
| `tempfile`           | `tempfile.gettempdir()` 提供系统临时目录统一存放 `.lock` 文件                                     |

### 3. 4 个关键工程取舍（Design Decisions）

1. **为什么 `seen_hashes` 只放内存不落盘，照样能防跨会话覆盖？**
   不同终端无需共享``seen_hashes``,
2. **为什么用 `read_bytes()` 算 SHA，而不是 `read_text()`？**
   `hashlib.sha256` 只接受原始字节，可避免文本模式隐式转换 `\r\n` 换行符导致指纹失真；单次读盘同时完成算指纹和 UTF-8 解码，10KB 文件算 SHA 仅约 `0.01ms`，对读速几乎零影响。
3. **为什么锁文件放系统临时目录（`/tmp`）且按路径哈希命名？**
   ① 不污染工作区和 `git status`；② 对 `Path.resolve()` 后的绝对路径哈希命名，防止不同目录下同名文件抢同一把锁；③ 独立锁文件不随目标文件新建或未来 `os.replace` 替换而改变 inode。
4. **为什么解锁放 `finally`、冲突时绝不刷新 `seen_hashes`？**
   解锁放 `finally` 保证写盘报错时不死锁（进程崩溃由操作系统内核自动回收 `flock`）；冲突时不刷新账本，强迫模型真正重读合并后再写入，防止直接重试覆盖。

### 4. 测试验证矩阵（`test_file_guard.py`）

|     场景编号     | 测试场景                                           | 预期与验证结果                                                            |
| :--------------: | :------------------------------------------------- | :------------------------------------------------------------------------ |
| **Case 1** | 新建文件直接写入                                   | 无需先 `read_file`，自动建目录并写入成功                                |
| **Case 2** | 已有文件未读先写                                   | 触发 Read-before-Write 拦截，返回「写入被拒绝」                           |
| **Case 3** | 双会话同时读 v1 → A 写 v2 → B 盲写 → B 重读合并 | B 首次写被「写入冲突」拦截且 A 的改动完整保留；B 重读 v2 合并后写 v3 成功 |
| **Case 4** | 显式传 `force_overwrite=True`                    | 跳过校验直接覆写生效                                                      |

---

## 五、行业主流 Agent 处理方式汇总（Claude Code / Codex / Pi）

跨会话覆写与并发竞态是开源 Coding Agent 领域的共性问题，三大主流架构的真实痛点与解法如下：

| Agent 架构                                                                                                                                             | 遇到的典型问题与官方 Issue                                                                                                                                                                                                        | 官方 / 社区核心解决手段                                                                                                                                                                                                            | 与本项目的对应关系                                                                                              |
| :----------------------------------------------------------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------------------------- |
| **Claude Code**([anthropics/claude-code](https://github.com/anthropics/claude-code))                                                              | • 同目录多会话互相覆写；• 并发写全局配置 `~/.claude.json` 出现 JSON 截断（`#18998` / `#28847` / `#28988` / `#29004`）；• 外部改动触发 `File has been unexpectedly modified`（`#7443` / `#10437` / `#12805`） | 1. **工具层 Stale-Read 检查**（先读再写 + 写前校验外部改动）；2. **官方原生 Git Worktree 隔离**（`claude --worktree` / `-w`，详见 [官方文档](https://code.claude.com/docs/en/worktrees)）；3. 共享状态改用原子写盘  | `FileGuard` 对齐了它的**第一道防线（工具层 Stale-Read 拦截）**；Worktree 是针对 Bash 旁路的物理隔离解法 |
| **OpenAI Codex**([openai/codex](https://github.com/openai/codex))                                                                                 | • 同目录多会话文件覆盖与上下文串味；• 并发 Git 命令抢锁报错 `.git/index.lock`（`#5034` / `#23661`）；• 并行服务抢端口、DB 与 `package-lock.json` 冲突                                                                  | 1. **CLI `--worktree` 与 Desktop Worktree 模式**（[官方文档](https://developers.openai.com/codex)）；2. `.worktreeinclude` 同步环境配置 + 动态隔离端口与 DB；3. `AGENTS.md` 边界声明并串行化 Git 写操作                 | 提示重型并行不仅要隔离文件，还需串行化 Git 合并与隔离运行时资源                                                 |
| **Pi Agent**([earendil-works/pi](https://github.com/earendil-works/pi/issues/2327) + [pi-edit-guard](https://github.com/jlrrequina/pi-edit-guard)) | • **单会话内部并行 Tool Calls**（`executeToolCallsParallel`）改同文件触发 TOCTOU 覆盖（[`#2327`](https://github.com/earendil-works/pi/issues/2327)）；• 多实例抢写配置、模型编辑参数出错及死循环                       | 1. 内置 `withFileLock(absolutePath, fn)` 实现同文件串行、异文件并行；2. 插件 `pi-edit-guard`（同名覆盖 `edit` + Hook）：**Stale-Edit 防覆盖 + 参数修复 + 写前快照 `/undo` + 死循环熔断**；3. 跨实例推荐 Git Worktree | 与 `FileGuard` 思想最同源；其**局部编辑、快照回滚与死循环熔断**是最直接的 v2 参考                       |

> [!NOTE]
> **行业核心共识**：工具层 Stale-Read 检查 + 短锁能 100% 拦住走专用工具的覆写；但只要开放终端 Bash 脚本直接写盘（如 `group_project` 事故中的 `run_nb_inproc.py`），就必须借助沙箱限制或物理目录隔离来兜底。

---

## 六、当前边界、Bash 旁路解法与演进路线

### 1. 当前 v1 边界

- **未含原子替换**：目前使用 `write_text`，极端崩溃或超大文件边写边读窗口需升级为同目录 `tempfile.mkstemp + os.replace`。
- **平台限制**：`fcntl` 仅限 macOS/Linux，跨平台支持 Windows 可替换为轻量库 `filelock`。
- **工具层边界**：可 100% 拦截 `ReadFile`/`WriteFile` 覆盖，但管不住通过 Bash 终端脚本旁路写盘。

### 2. 解决 Bash 脚本旁路覆盖的 4 条路径（不止 Git Worktree）

| 技术路径                                  | 核心做法                                                                            | 适用场景与优势                                | 局限性                                            |
| :---------------------------------------- | :---------------------------------------------------------------------------------- | :-------------------------------------------- | :------------------------------------------------ |
| **1. 沙箱禁写（堵死旁路）**         | Bash 仅限只读搜索与测试，禁止写工作区文件；所有写盘强制走 `WriteFile / FileGuard` | 轻量个人 Agent，改造成本最低                  | 会限制依赖脚本批量改文件的任务                    |
| **2. 目录副本隔离（不依赖 Git）**   | macOS APFS `cp -c` 写时复制克隆或 Docker / OverlayFS 隔离会话目录                 | **非 Git 仓库**且必须运行写盘脚本时可用 | 需自建目录 diff 与合并回写逻辑                    |
| **3. Git Worktree（行业主流首选）** | 每会话分配独立 worktree 与分支，写完统一过串行 Merge Gate                           | 原生三路合并、`diff3` 冲突标记与回滚        | 强依赖 Git；`.ipynb` 等大 JSON 易出大段行级冲突 |
| **4. 业务层专用化合并**             | 将高频整文件脚本（如重跑 `.ipynb`）封装为专用工具，只局部合入输出                 | 彻底避免 `.ipynb` / Markdown 结构冲突       | 只能覆盖预先封装的特定高频动作                    |

### 3. 三阶段演进路线图

```mermaid
flowchart LR
    V1["v1 已落地：工具层 FileGuard<br>• Read-before-Write 强制先读<br>• SHA-256 乐观锁比对<br>• fcntl.flock 跨进程短锁<br>• 4 场景并发测试验证通过"]
    V2["v2 工具层补强<br>• mkstemp + os.replace 原子替换<br>• 局部编辑 patch_file / edit_section<br>• 冲突返回 unified_diff 辅助合并<br>• 写前快照 /undo 与 USER.md 接入"]
    V3["v3 多 Agent 协同调度底座<br>• SQLite WAL 区块租约防重复劳动<br>• Git Worktree + 串行 diff3 Merge Gate<br>• 封装为标准 MCP Server 外部复用<br>• 步数/Token 熔断 + 自动化 Eval 评测"]

    V1 -->|"补全局部编辑与回滚"| V2
    V2 -->|"升级物理隔离与协议化"| V3
```
