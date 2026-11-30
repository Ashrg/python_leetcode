# 读写防覆盖修改说明

1. 问题背景: 在用Antigravity agent进行工作时 遇到一个session的修改文件被另一个session对同一个文件修改覆盖的问题。 故考虑在个人agent中添加保护措施 防止类似情况发生
2. 核心设计方案:
   1. Read before Write: 已有文件 之前未进行过操作读写，先直接拦截write_file操作 进行一次read操作
   2. SHA256锁: read时记录指纹值在seen_hashes中，进行write操作前先检验是否与已存的指纹相符，不一样则拒绝写入给LLM传回文件已修改信息
   3. 跨进程短锁: 一个session A进行读指纹操作和写入时，防止另一个session B在A读指纹时同时读指纹，在A进程结束写入后才解锁
3. 代码改动:
   * 新增file_guard.py 文件 核心修改，FileGuard类中构造符合方案设计中的write和read文件
   * 修改tools.py与main.py: tools.py中的ReadFile WriteFile工具注入guard 直接用guard类里面的read和write函数；main.py实例化共享的guard注入工具列表
4. 设计细节:
   * `seen_hashes`存储在内存中 不同session自用自查
   * `read`函数直接读byte文件 方便直接计算sha256 再转回utf-8编码
   * 锁文件时利用临时目录，文件直接用hash值命名 自动去重
5. 其它项目案例:
   * [github.com/jlrrequina/pi-edit-guard](https://github.com/jlrrequina/pi-edit-guard)  用于解决类似问题的插件
   * [code.claude.com/docs/en/worktrees](https://code.claude.com/docs/en/worktrees) 用worktree解决multi-agent结构下的问题
