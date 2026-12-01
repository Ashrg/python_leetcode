# React_Agent 读写防覆盖改造说明（FileGuard）

> **核心目标**：在不增加大模型认知负担、不引入第三方依赖的前提下，解决多会话并发写覆盖（Lost Update）与凭记忆盲写问题。

## 1. 真实事故复盘与代码缺陷

在 `group_project` 实际协作中，审计两个并行会话日志（`6e617ae0` 与 `331d75fe`）时，精准复现了一起精确到秒的 **跨会话静默覆盖（Lost Update）事故**（目标文件：`notebooks/group_project_draft.ipynb`，时间均为 `2026-11-24 +08:00`）

![真实事故时间线：21秒竞态窗口导致静默覆盖](docs/images/incident_timeline.png)

我自研的React_Agent的读写工具也会有类似的问题， 下面总结了修改前代码的三个缺陷

- **无状态裸覆盖**: `ReadFile` 与 `WriteFile` 各自独立 `open()`文件，写盘前不校验磁盘文件是否已被改动。多个会话各自读旧版后交替写入，触发典型 Lost Update。
- **缺少 Read-before-Write**: 在带跨会话历史记忆的 Agent 中，新会话容易凭记忆跳过 `read_file` 直接调 `write_file`。整文件覆盖模式直接清空前序会话或用户手工编辑内容。
- **无并发互斥与异常保护**: 缺乏跨进程排队锁。log中出现过并发抢写乱序的问题。

## 2. 核心设计方案

引入底层守卫类 `FileGuard`，对大模型完全透明（不新增工具），通过三层机制防护：

1. **Read-before-Write（先读再写）**
   修改已存在的文件前，若当前会话从未调用过 `read_file`，直接拒绝写入并返回提示，要求模型先读取再改（新建文件不受限）。
2. **SHA-256 乐观锁（CAS 防覆盖）**
   - `read()` 读取文件时，计算其 SHA-256 指纹并保存在当前会话内存 `seen_hashes` 中；
   - `write()` 落盘前，**现场重新计算硬盘上当前文件的实时 SHA-256**，与内存中的旧指纹比对；若不一致，说明文件已被其他会话或外部修改，立即拒绝写入并通知模型重新读取合并。
3. **跨进程短锁（`fcntl.flock`）**
   只在 `write()` 执行「重算磁盘 SHA → 比对 → 落盘」的几毫秒内加系统级排他锁，写完即在 `finally` 中解锁（不在大模型思考期间长期持锁，避免阻塞并发会话），防止两个进程在同一毫秒同时通过 SHA 校验后互相覆盖。

> **效果举例**：会话 A 和 B 同时读到 `doc.md (v1)` → A 先加锁验签通过并写入 `v2` → B 随后写入时排队拿锁，现场算出磁盘指纹已变为 `v2 ≠ v1`，被直接拦截 → B 重新 `read_file` 获取 `v2` 合并改动后再安全写入 `v3`。

```mermaid
flowchart LR
    A1["write_file(path, content)"] --> A2["open(lock_path) + flock(LOCK_EX)"]
    A2 --> A3{"目标文件已存在?"}
    A3 -->|"否 (新建文件)"| A6["mkdir + write_text 落盘"]
    A3 -->|"是 (修改已有)"| A4{"seen_hashes 中<br>有该路径指纹?"}
    A4 -->|"否 (未读先写)"| R1["写入被拒绝：提示先调用 read_file"]
    A4 -->|"是 (已读过)"| A5{"磁盘实时 SHA =<br>expected SHA?"}
    A5 -->|"否 (已被修改)"| R2["写入冲突：提示重读合并<br>(不更新 seen_hashes)"]
    A5 -->|"是 (版本一致)"| A6
    A6 --> A7["更新 seen_hashes 为新 SHA"]
    R1 --> A8["finally: flock(LOCK_UN) 释放锁"]
    R2 --> A8
    A7 --> A8
```

## 3. 代码改动

![FileGuard 依赖注入架构图](docs/images/file_guard_architecture.png)

- **新增 `file_guard.py`**：实现 `FileGuard` 类，封装带校验与锁保护的 `read()` 和 `write()` 方法。
- **修改 `tools.py`**：`ReadFile`、`WriteFile` 保留原有 `Tool(ABC)` 结构，通过构造函数注入 `guard`，将读写逻辑委托给 `guard.read()` / `guard.write()`，并更新工具描述告知模型先读再写与冲突重读规则。
- **修改 `main.py`**：实例化同一个 `guard = FileGuard()`，同时注入 `ReadFile(guard)` 与 `WriteFile(guard)` 以共享指纹账本。
- **新增 `test/test_file_guard.py`**：模拟双独立会话并发读写、未读盲写、缺失/二进制文件读取等场景验证防覆盖闭环。

### Before / After 代码对照（`main.py` + `tools.py`）

```python
# 改造前：ReadFile / WriteFile 各自直接 open()，互不通气
tools = [ReadFile(), WriteFile()]
# WriteFile.execute() -> with open(file_path, "w") as f: f.write(content)

# 改造后：单例 FileGuard 注入两个工具，对外工具名与参数对大模型完全透明
guard = FileGuard()
tools = [ReadFile(guard), WriteFile(guard)]
# ReadFile.execute()  -> return self.guard.read(file_path)
# WriteFile.execute() -> return self.guard.write(file_path, content)
```

### `FileGuard.write()` 核心校验骨架

```python
with open(self._lock_path(path), "a") as lock_file:
    fcntl.flock(lock_file, fcntl.LOCK_EX)          # 1. 跨进程排他短锁
    try:
        if path.exists():
            expected = self.seen_hashes.get(path)
            if expected is None:                   # 2. Read-before-Write 拦截
                return "写入被拒绝：... 请先调用 read_file"
            current = self._sha256(path.read_bytes())
            if current != expected:                # 3. SHA-256 乐观锁冲突检测（不刷新账本）
                return "写入冲突：... 请先重新调用 read_file 并合并后再写入"

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        self.seen_hashes[path] = self._sha256(path.read_bytes())
    finally:
        fcntl.flock(lock_file, fcntl.LOCK_UN)      # 4. 异常也保证解锁
```

## 4. 关键实现细节

- **严格区分两个 Hash（防混淆）**：
  - **内容 SHA**（`path.read_bytes()` → `seen_hashes`）：指纹对应“文件内容”，写前重算磁盘实时内容 SHA 与之比对，检测文件是否被其他会话改过；
  - **路径 Hash**（`str(target)` → `/tmp/agent_locks/<hash>.lock`）：仅用于生成唯一锁文件名，让不同进程对同一文件命中同一把锁（路径不变则锁文件名不变）。
- **为什么不让大模型手传 SHA（ACI 权衡）**：Agent 读写文件极其频繁，把 64 位 SHA 透传给模型会显著增加 Token 消耗，且模型抄写长字符串极易出错导致无谓失败；因此把确定性校验下沉到 `FileGuard` 内部，同时冲突时绝不刷新 `seen_hashes`，逼模型真正重读合并。
- **内存账本如何跨会话生效**：各会话的 `seen_hashes` 仅存各自内存中，真正的共享基准是**硬盘上的目标文件本身**；重启新会话时内存清空，正好强制先读盘。
- **按字节读取算指纹**：`read()` 先以原始字节（`bytes`）读入以便直接算 SHA-256（避免换行符隐式转换导致哈希偏差），再按 UTF-8 解码返回给模型。
- **为什么用独立 `.lock` 文件、且强杀不死锁**：
  - 不直接锁目标文件本身：一是新建文件时目标尚不存在，二是 `fcntl.flock` 绑定底层 **inode**，未来若升级 `os.replace` 原子替换会改变目标文件 inode 导致锁失效，而独立 `.lock` 放在系统临时目录既不污染项目、又永远不被替换；
  - 锁状态由操作系统内核在内存中托管，即便进程被 `kill -9` 强杀或异常崩溃来不及执行 `finally`，内核也会自动回收文件句柄并释放锁，不会永久死锁。

## 5. 验证测试与真实效果

通过独立测试脚本 `test/test_file_guard.py`（命令：`python3 -B test/test_file_guard.py`）模拟两个独立会话（`guard_a`、`guard_b`）并发读写，4 个核心场景全部验证通过（`ALL 4 SCENARIOS PASSED!`）：

| 测试场景 | 输入行为 | 实际输出与结果 |
| :--- | :--- | :--- |
| **新建文件** | 会话 A 直接 `write_file` 不存在路径 | 自动建父目录并写入成功，返回新建文件 SHA |
| **未读先写** | 会话 B 跳过 `read_file` 直接覆写 | 返回「写入被拒绝」，成功拦截盲写 |
| **双会话并发冲突** | A/B 同读 v1 → A 写 v2 → B 拿旧认知写 → B 重读合并 | B 首次写被「写入冲突」拦截且 A 改动完整保留；重读合并后写 v3 成功 |
| **异常文件容错** | 读取不存在文件 / 非 UTF-8 二进制文件 | 返回友好错误字符串，不击穿主循环 |

**触发冲突时返回给大模型的真实反馈示例**：

> `写入冲突：doc.md 在你上次读取后已被其他会话或外部修改 (expected=a1b2c3d4e5, current=f6e7d8c901)。请先重新调用 read_file 获取最新版本并合并改动后再写入。`

## 6. 行业同类方案参考

- **[pi-edit-guard](https://github.com/jlrrequina/pi-edit-guard)**（Pi Agent 插件）：与本方案同源，通过拦截 `edit` 工具做过期内容检查，并扩展了参数修复与快照 `/undo`。
- **[Claude Code Worktrees](https://code.claude.com/docs/en/worktrees)**：通过 Git Worktree 给并行会话分配独立目录，从物理层面彻底隔离并发修改。
- **[OpenAI Codex Worktree](https://developers.openai.com/codex)**：通过 CLI/Desktop Worktree 模式隔离工作区，并结合 `.worktreeinclude` 与 `AGENTS.md` 模块边界减少冲突。

> **分层互补定位**：`FileGuard` 与 `pi-edit-guard` 属于**工具层防护**（极轻、零 Git 依赖，低成本拦住常规读写覆盖）；Claude Code / Codex Worktree 属于**工作区物理隔离层**（隔离 Bash 脚本旁路，依托 Git 三路合并）。两者分层互补，而非相互替代。

## 7. 当前边界与后续演进

- **工具层边界（Bash 脚本旁路）**：`FileGuard` 可 100% 拦住走 `ReadFile`/`WriteFile` 的覆盖，但管不住终端脚本直接写盘 → 后续可采用**只读沙箱**或 **Git Worktree 物理隔离**兜底。
- **写入原子性**：当前使用 `write_text` 落盘，极端崩溃或边写边读窗口有半写风险 → 下一步升级为同目录 `tempfile.mkstemp + os.replace` **原子替换**。
- **编辑粒度与跨平台**：后续增加局部 `patch_file` 替代整文件覆写，将 `ManageUserMemory`（`USER.md`）接入同一守卫，并可将 `fcntl` 替换为 `filelock` 兼容 Windows。
