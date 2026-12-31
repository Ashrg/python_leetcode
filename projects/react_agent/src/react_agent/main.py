from __future__ import annotations

import argparse
import json
import signal
import sys
import threading
from pathlib import Path
from typing import Optional

from react_agent.config import (
    EXPLORE_MODEL,
    SKILLS_DIR,
    SPILLOVER_MAX_CHARS,
    TOOL_OUTPUTS_DIR,
    TRACES_DIR,
    USER_MD_PATH,
)
from react_agent.core.agent import Agent
from react_agent.runtime import (
    ApprovalOutcome,
    CancellationToken,
    ContextCompacted,
    LLMRetryScheduled,
    PermissionMode,
    PlanUpdated,
    RuntimeEvent,
    TextDelta,
    ToolCallFinished,
    ToolCallRequest,
    ToolCallStarted,
    TurnFinished,
)
from react_agent.skills import SkillLoader
from react_agent.tools.file_guard import FileGuard
from react_agent.tools.planning import UpdatePlan
from react_agent.tools.search_tools import GlobFiles, GrepSearch
from react_agent.tools.subagent import DelegateExplore, LoadSkill
from react_agent.tools.tools import (
    BashTool,
    EditFile,
    ManageUserMemory,
    ReadFile,
    ReadMemoryTopic,
    SearchHistory,
    Tool,
    ToolRiskLevel,
    WriteFile,
    WriteMemoryTopic,
)


def cli_approval_handler(req: ToolCallRequest, tool: Tool) -> ApprovalOutcome:
    """终端 HITL 审批交互回调。"""
    is_shell = tool.risk_level == ToolRiskLevel.EXEC_SHELL
    args_preview = json.dumps(req.parsed_args, ensure_ascii=False)
    # Shell 命令全量展示（高达 4000 字符安全上限），防止超 200 字符后半段隐藏危险参数
    preview_cap = 4000 if is_shell else 200
    if len(args_preview) > preview_cap:
        args_preview = args_preview[:preview_cap] + "..."
    print(f"\n[权限确认] 工具: {tool.name} (风险: {tool.risk_level.value})")
    print(f"  参数: {args_preview}")
    prompt_text = (
        "  是否允许执行？[y] 本次放行 / [N] 拒绝: "
        if is_shell
        else "  是否允许执行？[y] 本次放行 / [a] 本会话信任此工具 / [N] 拒绝: "
    )
    in_main_thread = threading.current_thread() is threading.main_thread()
    prev_sigint = signal.getsignal(signal.SIGINT) if in_main_thread else None
    try:
        # 临时恢复默认 SIGINT，避免自定义处理器触发 PEP 475 EINTR 重试导致 input() 无法 Ctrl+C 退出
        if in_main_thread:
            signal.signal(signal.SIGINT, signal.default_int_handler)
        answer = input(prompt_text).strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\n  已拒绝执行。")
        return ApprovalOutcome.DENY
    finally:
        if in_main_thread and prev_sigint is not None:
            signal.signal(signal.SIGINT, prev_sigint)

    if answer == "y":
        return ApprovalOutcome.ALLOW_ONCE
    if answer == "a" and not is_shell:
        return ApprovalOutcome.ALLOW_SESSION
    return ApprovalOutcome.DENY


class CliEventRenderer:
    """有状态终端事件渲染器：支持流式逐字输出且不重复打印最终回复。"""

    def __init__(self) -> None:
        self._streaming_step: Optional[int] = None
        self._streamed_any: bool = False

    def _close_stream_line(self) -> None:
        if self._streaming_step is not None:
            print()
            self._streaming_step = None

    def render(self, event: RuntimeEvent) -> None:
        if isinstance(event, TextDelta):
            if self._streaming_step != event.step:
                self._close_stream_line()
                print("\nAgent：", end="", flush=True)
                self._streaming_step = event.step
            print(event.delta, end="", flush=True)
            self._streamed_any = True
        elif isinstance(event, ContextCompacted):
            self._close_stream_line()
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
            self._close_stream_line()
            print(
                f"[Runtime] 模型接口瞬时异常（{event.error_type}），"
                f"{event.delay_seconds:.1f}s 后进行第 {event.attempt}/{event.max_retries} 次重试..."
            )
        elif isinstance(event, PlanUpdated):
            self._close_stream_line()
            icons = {"pending": "[ ]", "in_progress": "[>]", "done": "[x]", "skipped": "[-]"}
            summary = " | ".join(f"{icons[it.status]} {it.title}" for it in event.items)
            print(f"[计划更新] {summary}")
        elif isinstance(event, ToolCallStarted):
            self._close_stream_line()
            args_preview = json.dumps(event.arguments, ensure_ascii=False)
            if len(args_preview) > 120:
                args_preview = args_preview[:120] + "..."
            print(f"[工具开始] {event.tool_name}({args_preview})")
        elif isinstance(event, ToolCallFinished):
            self._close_stream_line()
            status_tag = "OK" if event.ok else "ERR"
            print(
                f"[工具完成] {event.tool_name} [{status_tag}, {event.duration_ms}ms] "
                f"{event.output_preview}"
            )
        elif isinstance(event, TurnFinished):
            streamed_final = self._streaming_step is not None
            self._close_stream_line()
            # 流式正常完成且最终步已逐字输出时不重复打印；中断/报错或非流式回复必须打印
            if not streamed_final or event.status != "completed":
                print(f"\nAgent：{event.final_reply}")
            if event.total_prompt_tokens > 0:
                print(
                    f"  [统计] steps={event.steps}, status={event.status}, "
                    f"prompt_tokens={event.total_prompt_tokens}, "
                    f"completion_tokens={event.total_completion_tokens}"
                )
            self._streamed_any = False


def render_event(event: RuntimeEvent) -> None:
    """兼容旧的无状态事件渲染入口。"""
    CliEventRenderer().render(event)


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ReAct Agent CLI")
    parser.add_argument(
        "--mode",
        choices=[m.value for m in PermissionMode],
        default=None,
        help=(
            "权限模式：strict（严格确认）| auto_edit（交互默认，工作区内写自动放行）| "
            "dont_ask（--prompt 无人值守默认：仅只读放行，其余直接拒绝）| yolo（全自动）"
        ),
    )
    parser.add_argument(
        "--resume",
        dest="resume_session_id",
        default=None,
        help="恢复指定 session_id 的历史会话（自动从 Checkpoint 续传并修复孤儿 tool_call_id）",
    )
    parser.add_argument(
        "--continue",
        dest="continue_last",
        action="store_true",
        help="恢复最近一次历史会话",
    )
    parser.add_argument(
        "--no-stream",
        action="store_true",
        help="禁用流式逐字输出，改用非流式等待整段回复",
    )
    parser.add_argument(
        "--prompt",
        default=None,
        help="非交互单轮模式（Headless）：直接执行一条提示词并退出，适合脚本与 CI 流水线",
    )
    parser.add_argument(
        "--json",
        dest="json_output",
        action="store_true",
        help="配合 --prompt 使用，以结构化 JSON 输出最终结果与统计信息",
    )
    parser.add_argument(
        "--preload-skill",
        dest="preload_skills",
        action="append",
        default=[],
        help="启动时强制预加载指定 Skill 的完整 SOP 到 System Prompt（可重复传参，适合专项 CI Worker）",
    )
    parser.add_argument(
        "--workspace",
        default=None,
        help="显式指定工作区沙箱根目录（默认当前工作目录，限制文件读写/搜索与 bash cwd 越界）",
    )
    args = parser.parse_args(argv)
    if args.mode is None:
        args.mode = (
            PermissionMode.DONT_ASK.value
            if args.prompt is not None
            else PermissionMode.AUTO_EDIT.value
        )
    return args


def main(argv: Optional[list[str]] = None) -> None:
    args = _parse_args(argv)
    mode = PermissionMode(args.mode)
    headless = args.prompt is not None
    workspace_root = Path(args.workspace).resolve() if args.workspace else Path.cwd().resolve()
    spillover_root = Path(TOOL_OUTPUTS_DIR).resolve()

    agent: Optional[Agent] = None
    try:
        guard = FileGuard(
            workspace_root=workspace_root,
            extra_readonly_roots=(spillover_root,),
        )
        tools = [
            ReadFile(guard),
            WriteFile(guard),
            EditFile(guard),
            GlobFiles(workspace_root=workspace_root),
            GrepSearch(
                workspace_root=workspace_root,
                extra_readonly_roots=(spillover_root,),
            ),
            # 配合 ToolOutputSpilloverMiddleware 提高 Bash 内部安全上限，防止先截断丢掉构建日志尾部报错
            BashTool(
                default_cwd=str(workspace_root),
                max_output_chars=1_000_000,
                workspace_root=workspace_root,
            ),
            ManageUserMemory(user_md_path=USER_MD_PATH),
        ]

        agent = Agent(
            tools=tools,
            permission_mode=mode,
            workspace_root=workspace_root,
            approval_handler=None if (headless or mode == PermissionMode.DONT_ASK) else cli_approval_handler,
            stream_llm=not (args.no_stream or args.json_output),
            trace_dir=TRACES_DIR,
            spillover_dir=spillover_root,
            spillover_max_chars=SPILLOVER_MAX_CHARS,
        )
        agent.register_tool(
            SearchHistory(
                agent.memory,
                current_session_id_getter=lambda: agent.session_id,
            )
        )
        agent.register_tool(ReadMemoryTopic(agent.memory.long_term))
        agent.register_tool(WriteMemoryTopic(agent.memory.long_term))
        agent.register_tool(UpdatePlan(agent.ctx))

        # 注册渐进式 Skills 加载器与只读探索子 Agent（默认复用主模型，可通过 EXPLORE_MODEL 覆盖）
        skill_loader = SkillLoader(SKILLS_DIR)
        agent.register_tool(LoadSkill(skill_loader))
        explore_model = EXPLORE_MODEL or agent.model_name
        agent.register_tool(
            DelegateExplore(
                parent_ctx=agent.ctx,
                client=agent.client,
                model_name=explore_model,
                llm_max_retries=agent.llm_max_retries,
                retry_base_delay=agent.retry_base_delay,
                spillover_dir=spillover_root,
                spillover_max_chars=SPILLOVER_MAX_CHARS,
                trace_dir=TRACES_DIR,
            )
        )

        # 注入长期记忆（MEMORY.md + USER.md + topics 索引）、可选预加载 SOP 与 Skills 目录索引
        long_term = agent.memory.get_long_term_memory()
        if long_term.strip():
            agent.messages[0]["content"] += f"\n\n## 用户长期记忆\n\n{long_term}"
        if args.preload_skills:
            preloaded = skill_loader.get_preloaded_prompt(args.preload_skills)
            if preloaded.strip():
                agent.messages[0]["content"] += f"\n\n{preloaded}"
        skills_index = skill_loader.get_index_prompt(exclude=args.preload_skills)
        if skills_index.strip():
            agent.messages[0]["content"] += f"\n\n{skills_index}"

        if args.resume_session_id:
            restored = agent.resume_session(args.resume_session_id)
            if not args.json_output:
                print(f"[会话恢复] 已恢复会话 {args.resume_session_id}（{restored} 条消息）")
        elif args.continue_last:
            res = agent.continue_last_session()
            if not args.json_output:
                if res is not None:
                    print(f"[会话恢复] 已继续最近会话 {res[0]}（{res[1]} 条消息）")
                else:
                    print("[会话恢复] 未找到历史会话，已开启新会话。")
    except Exception as exc:  # noqa: BLE001 — headless --json 模式下确保任何启动期异常都输出合法 JSON 并以非 0 退出
        if agent is not None:
            agent.close()
        if headless and args.json_output:
            print(
                json.dumps(
                    {
                        "session_id": agent.session_id if agent is not None else "",
                        "status": "error",
                        "error": f"{type(exc).__name__}: {exc}",
                        "final_reply": "",
                        "steps": 0,
                        "total_prompt_tokens": 0,
                        "total_completion_tokens": 0,
                        "plan": [],
                    },
                    ensure_ascii=False,
                )
            )
            sys.exit(1)
        raise

    if headless:
        status = "error"
        try:
            finished: Optional[TurnFinished] = None
            renderer = CliEventRenderer()
            for event in agent.run_stream(args.prompt):
                if isinstance(event, TurnFinished):
                    finished = event
                if not args.json_output:
                    renderer.render(event)
            status = finished.status if finished else "error"
            if args.json_output:
                payload = {
                    "session_id": agent.session_id,
                    "status": status,
                    "final_reply": finished.final_reply if finished else "",
                    "steps": finished.steps if finished else 0,
                    "total_prompt_tokens": finished.total_prompt_tokens if finished else 0,
                    "total_completion_tokens": finished.total_completion_tokens if finished else 0,
                    "plan": agent.ctx.metadata.get("plan", []),
                }
                print(json.dumps(payload, ensure_ascii=False))
        finally:
            agent.close()
        if status != "completed":
            sys.exit(1)
        return

    stream_tag = "on" if agent.runtime.stream_llm else "off"
    print(
        f"ReAct Agent 已启动 | 会话: {agent.session_id} | 权限模式: {mode.value} | "
        f"流式: {stream_tag} | 工具: {list(agent.tools.keys())}"
    )
    print("输入 quit / exit / q 退出；任务执行中按 Ctrl+C 可优雅中断当前轮次。")

    renderer = CliEventRenderer()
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

            def _on_sigint(signum, frame) -> None:
                if not cancel_token.is_cancelled:
                    print("\n[Runtime] 收到 Ctrl+C，正在安全收尾并中止当前任务（再次按 Ctrl+C 强制中断）...")
                    cancel_token.cancel("用户按下 Ctrl+C")
                elif callable(prev_handler):
                    prev_handler(signum, frame)
                else:
                    raise KeyboardInterrupt

            signal.signal(signal.SIGINT, _on_sigint)
            try:
                for event in agent.run_stream(user_input, cancel_token=cancel_token):
                    renderer.render(event)
            finally:
                signal.signal(signal.SIGINT, prev_handler)
    finally:
        agent.close()


if __name__ == "__main__":
    main()
