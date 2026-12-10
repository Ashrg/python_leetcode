
from react_agent.core.agent import Agent
from react_agent.tools.file_guard import FileGuard
from react_agent.config import USER_MD_PATH
from react_agent.tools.tools import (
    BashTool,
    EditFile,
    ManageUserMemory,
    ReadFile,
    SearchHistory,
    WriteFile,
)


def main():
    guard = FileGuard()
    tools = [
        ReadFile(guard),
        WriteFile(guard),
        EditFile(guard),
        BashTool(),
        ManageUserMemory(user_md_path=USER_MD_PATH),
    ]

    agent = Agent(tools=tools)
    agent.register_tool(SearchHistory(agent.memory))

    # 注入长期记忆（USER.md），整个 session 只注入一次
    long_term = agent.memory.get_long_term_memory()
    if long_term.strip():
        agent.messages[0]["content"] += f"\n\n## 用户长期记忆\n\n{long_term}"

    print(f" ReAct Agent 系统自带tools:{list(agent.tools.keys())}")
    print("  输入 quit / exit / q 退出")
 
    while True:
        try:
            user_input = input("\n你：").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见！")
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("再见！")
            break

        reply = agent.run(user_input)
        print(f"\nAgent：{reply}")
        
    #关闭数据库
    agent.memory.history_store.close()


if __name__ == "__main__":
    main()
