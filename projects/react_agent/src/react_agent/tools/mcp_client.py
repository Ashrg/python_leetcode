from __future__ import annotations

from collections import deque
import json
import os
import select
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence, Union

from pydantic import BaseModel

from react_agent.tools.tools import Tool, ToolResult, ToolRiskLevel

_SENSITIVE_ENV_TOKENS: frozenset[str] = frozenset(
    {
        "KEY",
        "APIKEY",
        "SECRET",
        "SECRETS",
        "TOKEN",
        "TOKENS",
        "PASS",
        "PASSWORD",
        "PASSWD",
        "PWD",
        "PAT",
        "JWT",
        "BEARER",
        "COOKIE",
        "CREDENTIAL",
        "CREDENTIALS",
    }
)

_SENSITIVE_ENV_FRAGMENTS: tuple[str, ...] = (
    "API_KEY",
    "APIKEY",
    "SECRET",
    "TOKEN",
    "PASSWORD",
    "PASSWD",
    "PGPASS",
    "CREDENTIAL",
    "PRIVATE_KEY",
    "ACCESS_KEY",
    "AUTH_HEADER",
    "BEARER",
    "COOKIE",
    "SESSION_ID",
    "SSH_AUTH_SOCK",
    "KUBECONFIG",
    "DATABASE_URL",
    "DB_URL",
    "POSTGRES_URL",
    "POSTGRES_URI",
    "REDIS_URL",
    "MONGO_URI",
    "MONGODB_URI",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "OPENAI_",
    "ANTHROPIC_",
    "DEEPSEEK_",
    "GEMINI_",
    "AWS_",
    "AZURE_",
    "GITHUB_",
    "GITLAB_",
    "GH_TOKEN",
    "PYPI_",
)


def build_sanitized_env(
    base_env: Optional[Mapping[str, str]] = None,
    *,
    extra_env: Optional[Mapping[str, str]] = None,
    allow_keys: Sequence[str] = (),
) -> dict[str, str]:
    """剥离父进程中的敏感密钥环境变量，防止子进程或 MCP Server 意外窃取凭证。"""
    source = os.environ if base_env is None else base_env
    allowed = {k.upper() for k in allow_keys}
    clean: dict[str, str] = {}
    for k, v in source.items():
        ku = k.upper()
        if ku in allowed:
            clean[k] = v
            continue
        parts = set(ku.split("_"))
        if ku == "PWD":
            parts.discard("PWD")
        if (
            bool(parts & _SENSITIVE_ENV_TOKENS)
            or any(frag in ku for frag in _SENSITIVE_ENV_FRAGMENTS)
        ):
            continue
        clean[k] = v
    if extra_env:
        clean.update(extra_env)
    return clean


class _EmptyParams(BaseModel):
    """MCPTool 占位模型；实际 JSON Schema 直接透传 MCP Server 的 inputSchema。"""


class MCPTool(Tool):
    """将远端/本地 MCP Server 暴露的工具动态适配为 React_Agent 原生 Tool。"""

    params_model = _EmptyParams

    def __init__(
        self,
        client: MCPStdioClient,
        *,
        remote_name: str,
        description: str,
        input_schema: Optional[dict[str, Any]] = None,
        local_name: Optional[str] = None,
        risk_level: ToolRiskLevel = ToolRiskLevel.WRITE_LOCAL,
        concurrent_safe: bool = False,
    ) -> None:
        self._client = client
        self.remote_name = remote_name
        self.name = local_name or remote_name
        self.description = description or f"MCP 工具：{remote_name}"
        self._input_schema: dict[str, Any] = (
            dict(input_schema)
            if isinstance(input_schema, dict) and input_schema
            else {"type": "object", "properties": {}}
        )
        self.risk_level = risk_level
        self.concurrent_safe = concurrent_safe

    def get_openai_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self._input_schema,
            },
        }

    def execute(self, **kwargs: Any) -> str:
        return self.execute_result(**kwargs).output

    def execute_result(self, **kwargs: Any) -> ToolResult:
        return self._client.call_tool(self.remote_name, kwargs)

    def safe_execute_result(self, raw_args: str | dict[str, Any]) -> ToolResult:
        """覆盖默认 Pydantic 校验：解析 JSON 对象并直接交给 MCP Server 执行与校验。"""
        if isinstance(raw_args, str):
            try:
                parsed: Any = json.loads(raw_args) if raw_args.strip() else {}
            except json.JSONDecodeError as exc:
                return ToolResult(
                    ok=False,
                    output=f"工具 '{self.name}' 参数 JSON 解析失败：{exc}。请修正后重试。",
                    error_code="invalid_json",
                )
        elif isinstance(raw_args, dict):
            parsed = raw_args
        else:
            return ToolResult(
                ok=False,
                output=f"工具 '{self.name}' 参数类型错误：期望 JSON 对象。",
                error_code="invalid_args_type",
            )

        if not isinstance(parsed, dict):
            return ToolResult(
                ok=False,
                output=f"工具 '{self.name}' 参数必须为 JSON 对象（dict）。",
                error_code="invalid_args_type",
            )

        try:
            return self._client.call_tool(self.remote_name, parsed)
        except Exception as exc:  # noqa: BLE001 — MCP 通信异常转为可读结构化错误
            return ToolResult(
                ok=False,
                output=f"MCP 工具 '{self.name}' 调用失败（{type(exc).__name__}）：{exc}",
                error_code="mcp_error",
            )


class MCPStdioClient:
    """轻量级纯标准库 MCP stdio 客户端（JSON-RPC 2.0，newline-delimited）。"""

    def __init__(
        self,
        command: Sequence[str],
        *,
        cwd: Optional[Union[str, Path]] = None,
        env: Optional[Mapping[str, str]] = None,
        timeout: float = 30.0,
        scrub_env: bool = True,
        client_name: str = "react-agent",
        client_version: str = "0.1.0",
    ) -> None:
        if not command:
            raise ValueError("MCP server command 不能为空。")
        self.command = list(command)
        self.cwd = str(cwd) if cwd is not None else None
        self.env = dict(env) if env is not None else None
        self.timeout = max(1.0, timeout)
        self.scrub_env = scrub_env
        self.client_name = client_name
        self.client_version = client_version

        self._proc: Optional[subprocess.Popen[bytes]] = None
        self._lock = threading.RLock()
        self._next_id = 0
        self._initialized = False
        self._read_buf = bytearray()
        self._stderr_lines: deque[str] = deque(maxlen=64)
        self._stderr_thread: Optional[threading.Thread] = None
        self.server_info: dict[str, Any] = {}

    def __enter__(self) -> MCPStdioClient:
        self.start()
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.close()

    def _drain_stderr(self, stream: Any) -> None:
        """后台持续消费子进程 stderr 到有界环形缓冲，防止日志写满管道引发死锁。"""
        try:
            while True:
                raw = stream.readline()
                if not raw:
                    break
                text = raw.decode("utf-8", errors="replace").strip()
                if text:
                    self._stderr_lines.append(text[:512])
        except Exception:  # noqa: BLE001 — 进程退出关闭管道时静默结束后台读线程
            return

    def start(self) -> dict[str, Any]:
        """启动 MCP Server 子进程并完成 initialize 握手（失败自动清理进程与管道）。"""
        with self._lock:
            if self._proc is not None and self._proc.poll() is None and self._initialized:
                return self.server_info
            if self._proc is not None:
                self.close()

            proc_env = (
                build_sanitized_env(extra_env=self.env)
                if self.scrub_env
                else ({**os.environ, **(self.env or {})})
            )
            self._read_buf.clear()
            self._stderr_lines.clear()
            self._proc = subprocess.Popen(
                self.command,
                cwd=self.cwd,
                env=proc_env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
                start_new_session=True,
            )
            if self._proc.stderr is not None:
                self._stderr_thread = threading.Thread(
                    target=self._drain_stderr,
                    args=(self._proc.stderr,),
                    name="mcp-stderr-drain",
                    daemon=True,
                )
                self._stderr_thread.start()

            try:
                init_result = self._request(
                    "initialize",
                    {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {},
                        "clientInfo": {
                            "name": self.client_name,
                            "version": self.client_version,
                        },
                    },
                )
                self.server_info = init_result if isinstance(init_result, dict) else {}
                self._notify("notifications/initialized", {})
                self._initialized = True
                return self.server_info
            except BaseException:
                self.close()
                raise

    def _send_line(self, payload: dict[str, Any]) -> None:
        assert self._proc is not None and self._proc.stdin is not None
        raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        self._proc.stdin.write(raw)
        self._proc.stdin.flush()

    def _notify(self, method: str, params: Optional[dict[str, Any]] = None) -> None:
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                raise RuntimeError("MCP Server 进程未运行。")
            msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
            if params is not None:
                msg["params"] = params
            self._send_line(msg)

    def _read_line_with_timeout(self, deadline: float) -> str:
        """从非缓冲二进制管道按行读取：先检查内存缓冲再 select + os.read，彻底杜绝假超时与半行阻塞。"""
        assert self._proc is not None and self._proc.stdout is not None
        fd = self._proc.stdout.fileno()

        while True:
            nl_idx = self._read_buf.find(b"\n")
            if nl_idx != -1:
                line_bytes = bytes(self._read_buf[: nl_idx + 1])
                del self._read_buf[: nl_idx + 1]
                return line_bytes.decode("utf-8", errors="replace")

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"等待 MCP Server 响应超时（>{self.timeout}s）。")

            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                raise TimeoutError(f"等待 MCP Server 响应超时（>{self.timeout}s）。")

            chunk = os.read(fd, 4096)
            if not chunk:
                if self._read_buf:
                    tail = bytes(self._read_buf).decode("utf-8", errors="replace")
                    self._read_buf.clear()
                    return tail
                err_tail = " | ".join(list(self._stderr_lines)[-5:])
                detail = f"（stderr: {err_tail[:500]}）" if err_tail else ""
                raise RuntimeError(f"MCP Server 提前关闭输出流{detail}。")
            self._read_buf.extend(chunk)

    def _request(
        self, method: str, params: Optional[dict[str, Any]] = None
    ) -> Any:
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                raise RuntimeError("MCP Server 进程未启动或已退出。")

            self._next_id += 1
            req_id = self._next_id
            payload: dict[str, Any] = {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": method,
            }
            if params is not None:
                payload["params"] = params
            self._send_line(payload)

            deadline = time.monotonic() + self.timeout
            while True:
                raw_line = self._read_line_with_timeout(deadline).strip()
                if not raw_line:
                    continue
                try:
                    msg = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(msg, dict):
                    continue
                # 忽略服务器推送的通知（无 id）或非当前请求 id
                if msg.get("id") != req_id:
                    continue
                if "error" in msg and msg["error"] is not None:
                    err = msg["error"]
                    code = err.get("code") if isinstance(err, dict) else "unknown"
                    message = err.get("message") if isinstance(err, dict) else str(err)
                    raise RuntimeError(f"MCP JSON-RPC 错误 [{code}]: {message}")
                return msg.get("result")

    def list_tools(self) -> list[dict[str, Any]]:
        """拉取 MCP Server 注册的全部工具定义。"""
        result = self._request("tools/list", {})
        if not isinstance(result, dict):
            return []
        tools = result.get("tools")
        return list(tools) if isinstance(tools, list) else []

    def call_tool(self, name: str, arguments: Optional[dict[str, Any]] = None) -> ToolResult:
        """调用远端 MCP 工具，将 content 数组与 isError 解包为结构化 ToolResult。"""
        result = self._request(
            "tools/call",
            {"name": name, "arguments": arguments or {}},
        )
        if not isinstance(result, dict):
            return ToolResult(ok=True, output=str(result))

        is_error = bool(result.get("isError", False))
        blocks = result.get("content") or []
        texts: list[str] = []
        if isinstance(blocks, list):
            for blk in blocks:
                if isinstance(blk, dict):
                    if blk.get("type") == "text" and isinstance(blk.get("text"), str):
                        texts.append(blk["text"])
                    else:
                        texts.append(json.dumps(blk, ensure_ascii=False))
                else:
                    texts.append(str(blk))
        output = "\n".join(texts).strip() or json.dumps(result, ensure_ascii=False)
        return ToolResult(
            ok=not is_error,
            output=output,
            error_code="mcp_tool_error" if is_error else None,
        )

    def build_tools(
        self,
        *,
        name_prefix: str = "",
        default_risk_level: ToolRiskLevel = ToolRiskLevel.WRITE_LOCAL,
        risk_overrides: Optional[Mapping[str, ToolRiskLevel]] = None,
        concurrent_safe_tools: Sequence[str] = (),
    ) -> list[MCPTool]:
        """自动发现 MCP 工具并包装为原生 Tool 列表，直接对接 PermissionPolicy。"""
        overrides = dict(risk_overrides or {})
        concurrent_set = set(concurrent_safe_tools)
        wrapped: list[MCPTool] = []
        for spec in self.list_tools():
            remote_name = str(spec.get("name") or "").strip()
            if not remote_name:
                continue
            local_name = f"{name_prefix}{remote_name}" if name_prefix else remote_name
            risk = overrides.get(remote_name, default_risk_level)
            is_concurrent = remote_name in concurrent_set and risk == ToolRiskLevel.READ_ONLY
            wrapped.append(
                MCPTool(
                    self,
                    remote_name=remote_name,
                    local_name=local_name,
                    description=str(spec.get("description") or ""),
                    input_schema=spec.get("inputSchema"),
                    risk_level=risk,
                    concurrent_safe=is_concurrent,
                )
            )
        return wrapped

    def close(self) -> None:
        """优雅终止 MCP Server 进程组并回收资源。"""
        proc = self._proc
        self._proc = None
        self._initialized = False
        self._read_buf.clear()
        if proc is None:
            return
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except OSError:
            pass
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
        for pipe in (proc.stdout, proc.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass
        if self._stderr_thread is not None and self._stderr_thread.is_alive():
            self._stderr_thread.join(timeout=0.5)
        self._stderr_thread = None
