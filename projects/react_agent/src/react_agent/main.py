from __future__ import annotations

import argparse
import json
import signal
from typing import Optional

from react_agent.config import USER_MD_PATH
from react_agent.core.agent import Agent
from react_agent.runtime import (
    ApprovalOutcome,
    CancellationToken,
    ContextCompacted,
    LLMRetryScheduled,
    PermissionMode,
    RuntimeEvent,
    ToolCallFinished,
    ToolCallRequest,
    ToolCallStarted,
    TurnFinished,
)
from react_agent.tools.file_guard import FileGuard
from react_agent.tools.tools import (
    BashTool,
    EditFile,
    ManageUserMemory,
    ReadFile,
    SearchHistory,
    Tool,
    WriteFile,
)


def cli_approval_handler(req: ToolCallRequest, tool: Tool) -> ApprovalOutcome:
    """终端 HITL 审批交互回调。"""
    args_preview = json.dumps(req.parsed_args, ensure_ascii=False)
    if len(args_preview) > 200:
        args_preview = args_preview[:200] + "..."
    print(f"\n[权限确认] 工具: {tool.name} (风险: {tool.risk_level.value})")
    print(f"  参数: {args_preview}")
    try:
        answer = input("  是否允许执行？[y] 本次放行 / [a] 本会话信任此工具 / [N] 拒绝: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\n  已拒绝执行。")
        return ApprovalOutcome.DENY

    if answer == "y":
        return ApprovalOutcome.ALLOW_ONCE
    if answer == "a":
        return ApprovalOutcome.ALLOW_SESSION
    return ApprovalOutcome.DENY


def render_event(event: RuntimeEvent) -> None:
    """将 RuntimeEvent 渲染到终端输出（纯展示层）。"""
    if isinstance(event, ContextCompacted):
        if event.level == "micro":
            print(
                f"[记忆系统] 已触发微压缩：归档 {event.archived_tool_count} 条旧工具输出"
                f"（{event.tokens_before} -> {event.tokens_after} tokens）"
            )
        elif event.level == "summary":
            print(
                f"[记忆系统] 上下文已压缩，第 {event.summary_round} 轮摘要"
                f"（{event.tokens_before} -> {event.tokens_after} tokens）"
            )
        elif event.level == "emergency":
            print(
                f"[记忆系统] 已触发紧急硬截断兜底"
                f"（{event.tokens_before} -> {event.tokens_after} tokens）"
            )
    elif isinstance(event, LLMRetryScheduled):
        print(
            f"[Runtime] 模型接口瞬时异常（{event.error_type}），"
            f"{event.delay_seconds:.1f}s 后进行第 {event.attempt}/{event.max_retries} 次重试..."
        )
    elif isinstance(event, ToolCallStarted):
        args_preview = json.dumps(event.arguments, ensure_ascii=False)
        if len(args_preview) > 120:
            args_preview = args_preview[:120] + "..."
        print(f"[工具开始] {event.tool_name}({args_preview})")
    elif isinstance(event, ToolCallFinished):
        status_tag = "OK" if event.ok else "ERR"
        print(
            f"[工具完成] {event.tool_name} [{status_tag}, {event.duration_ms}ms] "
            f"{event.output_preview}"
        )
    elif isinstance(event, TurnFinished):
        print(f"\nAgent：{event.final_reply}")
        if event.total_prompt_tokens > 0:
            print(
                f"  [统计] steps={event.steps}, status={event.status}, "
                f"prompt_tokens={event.total_prompt_tokens}, "
                f"completion_tokens={event.total_completion_tokens}"
            )


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ReAct Agent CLI")
    parser.add_argument(
        "--mode",
        choices=[m.value for m in PermissionMode],
        default=PermissionMode.AUTO_EDIT.value,
        help="权限模式：strict（严格确认）| auto_edit（默认，工作区内写自动放行）| yolo（全自动）",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> None:
    args = _parse_args(argv)
    mode = PermissionMode(args.mode)

    guard = FileGuard()
    tools = [
        ReadFile(guard),
        WriteFile(guard),
        EditFile(guard),
        BashTool(),
        ManageUserMemory(user_md_path=USER_MD_PATH),
    ]

    agent = Agent(
        tools=tools,
        permission_mode=mode,
        approval_handler=cli_approval_handler,
    )
    agent.register_tool(SearchHistory(agent.memory))

    # 注入长期记忆（USER.md），整个 session 只注入一次
    long_term = agent.memory.get_long_term_memory()
    if long_term.strip():
        agent.messages[0]["content"] += f"\n\n## 用户长期记忆\n\n{long_term}"

    print(f"ReAct Agent 已启动 | 权限模式: {mode.value} | 工具: {list(agent.tools.keys())}")
    print("输入 quit / exit / q 退出；任务执行中按 Ctrl+C 可优雅中断当前轮次。")

    try:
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

            cancel_token = CancellationToken()
            prev_handler = signal.getsignal(signal.SIGINT)

            def _on_sigint(_signum, _frame) -> None:
                if not cancel_token.is_cancelled:
                    print("\n[Runtime] 收到 Ctrl+C，正在安全收尾并中止当前任务...")
                    cancel_token.cancel("用户按下 Ctrl+C")

            signal.signal(signal.SIGINT, _on_sigint)
            try:
                for event in agent.run_stream(user_input, cancel_token=cancel_token):
                    render_event(event)
            finally:
                signal.signal(signal.SIGINT, prev_handler)
    finally:
        agent.close()


if __name__ == "__main__":
    main()
