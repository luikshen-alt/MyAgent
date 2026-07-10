"""
命令安全检查器 — 在命令执行前进行安全校验

从原 tools.py 中的 _is_command_safe 迁移而来，
根据 constitution/machine-enforceable.yaml 的规则进行增强。
"""
import re
import os
from typing import Optional
from backend.guardrails.constitutional import ConstitutionalGuard


# 危险命令模式（正则），与 constitution/machine-enforceable.yaml 保持同步
DANGEROUS_PATTERNS = [
    (r"\bformat\b",               "格式化磁盘"),
    (r"del\s+/[sfq]",             "强制递归删除文件 — 已被拦截，请使用回收站方式"),
    (r"rm\s+-rf",                 "递归强制删除（Linux）"),
    (r"\bshutdown\b",             "关机/重启操作"),
    (r"\brestart\b",              "重启操作"),
    (r"\bdiskpart\b",             "磁盘分区工具"),
    (r"reg\s+delete",             "删除注册表项"),
    (r"wmic\s+.*delete",          "WMIC 删除操作"),
    (r">\s*/dev/sd",              "覆写磁盘设备"),
    (r"\bmkfs\.",                 "格式化文件系统"),
    (r"dd\s+if=",                 "磁盘直接写入"),
]

# 强制永久删除的标记（用户明确说"彻底删除"/"永久删除"时才会用）
FORCE_DELETE_FLAGS = ["/f", "/q", "/s"]

# 回收站删除的 PowerShell 模板
# 用法: RECYCLE_FILE_TEMPLATE.format(filepath="C:\\path\\to\\file")
RECYCLE_FILE_TEMPLATE = (
    'powershell -Command "'
    'Add-Type -AssemblyName Microsoft.VisualBasic;'
    "[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile("
    "'{filepath}', 'OnlyErrorDialogs', 'SendToRecycleBin'"
    ')"'
)

RECYCLE_DIR_TEMPLATE = (
    'powershell -Command "'
    'Add-Type -AssemblyName Microsoft.VisualBasic;'
    "[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory("
    "'{dirpath}', 'OnlyErrorDialogs', 'SendToRecycleBin'"
    ')"'
)


class CommandSafetyChecker:
    """
    系统命令安全检查器。

    多层级检查：
    1. 本地关键词/模式匹配（快速拦截）
    2. 删除命令重定向到回收站（安全策略）
    3. 宪法规则引擎（统一安全策略）
    """

    def __init__(self, extra_blocked_keywords: Optional[list[str]] = None):
        self.extra_blocked = extra_blocked_keywords or []
        self.guard = ConstitutionalGuard.get_instance()

    def check(self, command: str) -> tuple[bool, str]:
        """
        检查命令是否安全可执行。

        Returns:
            (is_safe, reason)
        """
        command_lower = command.lower()

        # 1. 额外禁止关键词检查（来自 .env 配置）
        for keyword in self.extra_blocked:
            if keyword.lower() in command_lower:
                return False, f"命令包含被禁止的关键词: {keyword}"

        # 2. 危险模式检查 — 注意：del /f /q /s 会被拦截
        for pattern, description in DANGEROUS_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                return False, f"命令被拦截: {description} (匹配: {pattern})"

        # 3. 宪法规则引擎统一检查
        verdict = self.guard.check_input(command)
        if not verdict.allowed:
            return False, verdict.message

        return True, "ok"

    # ------------------------------------------------------------------
    # 删除命令处理
    # ------------------------------------------------------------------

    def is_delete_command(self, command: str) -> bool:
        """判断是否为删除文件/目录的命令"""
        stripped = command.strip().lower()
        return stripped.startswith("del ") or stripped.startswith("erase ")

    def is_force_delete(self, command: str) -> bool:
        """
        判断是否为强制永久删除。

        条件：命令中包含 /f (force) 或 /q (quiet, 跳过确认) 或 /s (递归子目录)。
        只有用户明确说"彻底删除""永久删除""强制删除"时才会传入这些 flag。
        """
        parts = command.strip().split()
        for part in parts:
            if part.lower() in FORCE_DELETE_FLAGS:
                return True
        return False

    def convert_to_recycle_bin(self, command: str) -> str:
        """
        将普通 del 命令转换为 PowerShell 回收站删除。

        自动判断目标是文件还是目录。
        """
        # 提取文件/目录路径
        stripped = command.strip()
        parts = stripped.split(None, 1)  # split on whitespace, max 1 split
        if len(parts) < 2:
            return command  # 没有路径，无法转换，原样返回

        target = parts[1].strip()  # 目标路径

        # 去除引号和通配符
        target = target.strip('"').strip("'")

        # 如果有通配符（* 或 ?），无法用 Recycle Bin 方法，返回转换不了的提示
        if "*" in target or "?" in target:
            return command  # 通配符删除不走回收站，保留原样

        # 检查是文件还是目录
        if os.path.isdir(target):
            return RECYCLE_DIR_TEMPLATE.format(dirpath=target)
        else:
            # 默认为文件（文件不存在也会返回错误，由执行层处理）
            return RECYCLE_FILE_TEMPLATE.format(filepath=target)
