"""
系统命令执行工具

支持:
- 普通命令: subprocess.run (同步，等待完成)
- start 命令: subprocess.Popen (异步，立即返回，不阻塞)
- 进程管理: 注册运行中的进程，支持取消
"""
import subprocess
import threading
import time
from typing import Optional

from langchain_core.tools import tool as langchain_tool

from backend.core.executor.base import ToolInterface, ToolResult
from tools.command_executor.safety import CommandSafetyChecker
from backend.config.settings import Settings


def _safe_decode(data: bytes) -> str:
    """智能解码：优先 GBK（Windows 中文），失败则 UTF-8，最终 replace 兜底"""
    if not data:
        return ""
    for encoding in ("gbk", "utf-8", "latin-1"):
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


# ----------------------------------------------------------------
# 进程注册表 — 管理后台运行的进程，支持取消
# ----------------------------------------------------------------

class ProcessRegistry:
    """全局进程注册表，追踪通过 start 启动的后台进程"""

    def __init__(self):
        self._processes: dict[str, subprocess.Popen] = {}
        self._lock = threading.Lock()

    def register(self, pid: str, proc: subprocess.Popen) -> None:
        with self._lock:
            self._processes[pid] = proc

    def cancel(self, pid: str) -> bool:
        """取消指定进程，返回是否成功"""
        with self._lock:
            proc = self._processes.pop(pid, None)
        if proc and proc.poll() is None:
            proc.terminate()
            return True
        return False

    def list_running(self) -> list[str]:
        with self._lock:
            return [pid for pid, p in self._processes.items() if p.poll() is None]


_process_registry = ProcessRegistry()


def get_process_registry() -> ProcessRegistry:
    return _process_registry


# ----------------------------------------------------------------
# SystemCommandTool
# ----------------------------------------------------------------

class SystemCommandTool(ToolInterface):
    """
    Windows 系统命令执行工具。

    智能区分命令类型：
    - start 开头 → Popen 异步执行，立即返回"正在启动..."
    - 其他命令   → subprocess.run 同步执行，等待完成
    """

    def __init__(self):
        settings = Settings.get_instance()
        self.timeout = settings.security.command_timeout
        self.safety_checker = CommandSafetyChecker(
            extra_blocked_keywords=settings.security.blocked_keywords
        )
        self.registry = _process_registry

    # ----- ToolInterface 实现 -----

    def get_name(self) -> str:
        return "run_system_command"

    def get_description(self) -> str:
        return (
            "在你的 Windows 电脑上执行一条系统命令。\n"
            "使用场景：检查程序是否存在(where 程序名)、启动应用程序(start 程序名)、"
            "查看目录(dir)、管理系统服务(net start/stop)、"
            "获取系统信息(systeminfo)、查看文件内容(type)等。\n"
            "启动程序前必须先用 where 命令检查程序是否存在！"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "要执行的系统命令，如 'where chrome', 'dir C:\\Users', 'start notepad'",
                },
                "working_dir": {
                    "type": "string",
                    "description": "命令执行的工作目录，默认为当前目录",
                    "default": ".",
                },
            },
            "required": ["command"],
        }

    def execute(self, command: str, working_dir: str = ".") -> ToolResult:
        """执行命令"""
        original_command = command

        # ---- 删除命令：默认进回收站 ----
        if self.safety_checker.is_delete_command(command):
            if not self.safety_checker.is_force_delete(command):
                # 普通删除 → 转换为回收站删除
                command = self.safety_checker.convert_to_recycle_bin(command)
                if command != original_command:
                    # 记录转换信息（将在结果中体现）
                    pass

        # 安全检查
        safe, reason = self.safety_checker.check(command)
        if not safe:
            return ToolResult(success=False, output="", error=reason)

        # 判断是否为 start 启动命令
        is_start_command = command.strip().lower().startswith("start ")

        if is_start_command:
            return self._execute_start(command, working_dir)
        else:
            return self._execute_sync(command, working_dir)

    def _execute_start(self, command: str, working_dir: str) -> ToolResult:
        """
        异步启动程序（Popen），非阻塞，立即返回。
        程序在后台运行，通过进程注册表追踪。
        """
        try:
            proc = subprocess.Popen(
                command,
                shell=True,
                cwd=working_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            # 短暂等待，检查是否立即失败（如程序不存在、路径错误）
            try:
                returncode = proc.wait(timeout=0.5)
                # 如果这里就返回了，说明程序立即退出了（可能报错）
                stderr = _safe_decode(proc.stderr.read() if proc.stderr else b"")
                stdout = _safe_decode(proc.stdout.read() if proc.stdout else b"")
                if returncode != 0:
                    error_msg = stderr or f"程序以返回码 {returncode} 退出"
                    return ToolResult(success=False, output="", error=error_msg)
                return ToolResult(
                    success=True,
                    output=f"程序已启动并退出，返回码: {returncode}\n{stdout}",
                )
            except subprocess.TimeoutExpired:
                # 0.5 秒后程序还在运行 → 说明启动成功，是长期运行的程序
                pass

            # 注册进程，分配 ID
            pid = f"proc_{int(time.time() * 1000)}"
            self.registry.register(pid, proc)

            # 提取程序名用于友好提示
            prog_name = command.replace("start ", "").replace('"', "").strip().split()[0]

            return ToolResult(
                success=True,
                output=(
                    f"正在启动 {prog_name}..."
                ),
                metadata={
                    "mode": "async",
                    "process_id": pid,
                    "message": f"程序 {prog_name} 已在后台启动。",
                },
            )

        except FileNotFoundError:
            cmd_name = command.split()[1] if len(command.split()) > 1 else command
            return ToolResult(success=False, output="", error=f"程序未找到: {cmd_name}")
        except Exception as e:
            return ToolResult(success=False, output="", error=f"{type(e).__name__}: {str(e)}")

    def _execute_sync(self, command: str, working_dir: str) -> ToolResult:
        """同步执行命令（subprocess.run），适用于非 start 的命令"""
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=working_dir,
                capture_output=True,
                timeout=self.timeout,
            )
            stdout = _safe_decode(result.stdout)
            stderr = _safe_decode(result.stderr)

            output_parts = []
            if stdout:
                output_parts.append(stdout.strip())
            if stderr:
                output_parts.append(f"[stderr] {stderr.strip()}")
            output = "\n".join(output_parts) if output_parts else f"命令执行完毕，返回码: {result.returncode}"

            # 如果 stderr 包含 "Could not find"，标记为失败并提供友好提示
            if "Could not find" in stderr:
                return ToolResult(
                    success=False,
                    output=output,
                    error=f"未找到目标: {stderr.strip()}",
                )

            return ToolResult(success=True, output=output, metadata={"returncode": result.returncode})

        except subprocess.TimeoutExpired:
            return ToolResult(success=False, output="", error=f"命令执行超时（超过 {self.timeout} 秒）")
        except FileNotFoundError:
            cmd_name = command.split()[0] if command.split() else command
            return ToolResult(success=False, output="", error=f"程序未找到: {cmd_name}")
        except Exception as e:
            return ToolResult(success=False, output="", error=f"{type(e).__name__}: {str(e)}")


# ----------------------------------------------------------------
# LangChain @tool 兼容函数
# ----------------------------------------------------------------

_tool_instance = SystemCommandTool()


@langchain_tool
def run_system_command(command: str, working_dir: str = ".") -> str:
    """
    在你的 Windows 电脑上执行一条系统命令。

    重要：启动程序前必须先用 where 命令检查程序是否存在！
    例如:
      - 先用 where chrome 检查 Chrome 是否安装
      - 如果 where 返回路径，再用 start chrome 启动
      - 如果 where 返回 "Could not find"，告知用户程序不存在

    使用场景:
      - 检查程序是否存在: where chrome, where notepad
      - 启动应用程序: start notepad, start chrome
      - 查看目录内容: dir C:\\Users
      - 查看文件内容: type README.md
      - 管理系统服务: net start mysql
      - 获取系统信息: systeminfo, tasklist

    安全限制：禁止执行格式化磁盘、强制递归删除、关机重启等危险操作。

    参数:
        command: 要执行的系统命令字符串
        working_dir: 命令执行的工作目录，默认为当前目录
    """
    result = _tool_instance.execute(command=command, working_dir=working_dir)
    if result.success:
        return result.output
    return f"❌ {result.error}"
