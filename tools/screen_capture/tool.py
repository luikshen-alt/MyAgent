"""
屏幕截图工具

支持:
- 全屏截图（full）
- 活动窗口截图（active_window）— 通过 Windows API 获取前台窗口
- 截图保存到临时目录，发送后自动清理，不浪费磁盘空间

技术栈:
- PIL/Pillow ImageGrab — 屏幕捕获
- ctypes + Windows User32 API — 活动窗口检测（零额外依赖）

v1.0
"""
import ctypes
from ctypes import wintypes
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from PIL import ImageGrab
from langchain_core.tools import tool as langchain_tool

from backend.core.executor.base import ToolInterface, ToolResult

# ---------------------------------------------------------------------------
# Windows API（通过 ctypes 调用，零额外依赖）
# ---------------------------------------------------------------------------
user32 = ctypes.windll.user32


class RECT(ctypes.Structure):
    """Windows RECT 结构体"""
    _fields_ = [
        ("left",   ctypes.c_long),
        ("top",    ctypes.c_long),
        ("right",  ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


def _get_active_window_info() -> tuple[int, int, int, int, str]:
    """
    获取当前活动窗口的位置和标题。

    Returns:
        (left, top, right, bottom, title)
        如果获取失败，返回全屏尺寸和默认标题。
    """
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return (0, 0, 1920, 1080, "全屏（无活动窗口）")

    # 获取窗口位置
    rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return (0, 0, 1920, 1080, "全屏（无法获取窗口位置）")

    # 获取窗口标题
    title_len = user32.GetWindowTextLengthW(hwnd)
    if title_len > 0:
        buf = ctypes.create_unicode_buffer(title_len + 1)
        user32.GetWindowTextW(hwnd, buf, title_len + 1)
        title = buf.value
    else:
        title = "无标题窗口"

    left, top, right, bottom = rect.left, rect.top, rect.right, rect.bottom

    # 检查窗口是否合理（最小化时坐标可能为负或极小）
    width = right - left
    height = bottom - top

    if width <= 50 or height <= 50:
        # 窗口可能被最小化，回退到全屏
        screen_width = user32.GetSystemMetrics(0)   # SM_CXSCREEN
        screen_height = user32.GetSystemMetrics(1)  # SM_CYSCREEN
        return (0, 0, screen_width, screen_height, f"全屏（窗口「{title}」已最小化）")

    return (left, top, right, bottom, title)


def _get_screenshot_dir() -> Path:
    """获取截图临时目录，确保其存在"""
    dir_path = Path(tempfile.gettempdir()) / "MyAgent" / "screenshots"
    dir_path.mkdir(parents=True, exist_ok=True)
    return dir_path


# ---------------------------------------------------------------------------
# ScreenCaptureTool
# ---------------------------------------------------------------------------

class ScreenCaptureTool(ToolInterface):
    """
    屏幕截图工具 — 支持全屏和活动窗口两种模式。

    截图保存到系统临时目录（%TEMP%\\MyAgent\\screenshots\\），
    配合 cleanup_screenshots 函数使用，发完即删，不浪费磁盘。
    """

    def __init__(self):
        self.screenshot_dir = _get_screenshot_dir()

    # ----- ToolInterface 实现 -----

    def get_name(self) -> str:
        return "capture_screen"

    def get_description(self) -> str:
        return (
            "截取当前电脑屏幕，保存为 PNG 图片文件。\n"
            "使用场景：\n"
            "- 操作完成后截图确认结果（如「提交成功」的页面）\n"
            "- 查看电脑当前状态\n"
            "- 将截图作为附件发送给用户\n"
            "截图保存在临时目录，发送后记得用 cleanup_screenshots 清理！"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "mode": {
                    "type": "string",
                    "enum": ["full", "active_window"],
                    "description": (
                        "截图模式：\n"
                        "- 'full': 截取整个屏幕（默认）\n"
                        "- 'active_window': 仅截取当前活动窗口（如果有的话）"
                    ),
                    "default": "full",
                },
            },
            "required": [],
        }

    def execute(self, mode: str = "full") -> ToolResult:
        """执行截图"""
        try:
            # 生成文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"screenshot_{mode}_{timestamp}.png"
            filepath = self.screenshot_dir / filename

            if mode == "full":
                img = ImageGrab.grab(all_screens=True)
                context_info = "全屏截图"

            elif mode == "active_window":
                left, top, right, bottom, win_title = _get_active_window_info()
                img = ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=True)
                context_info = f"活动窗口「{win_title}」"

            else:
                return ToolResult(
                    success=False, output="",
                    error=f"不支持的截图模式: {mode}，可选值为 'full' 或 'active_window'",
                )

            # 保存为 PNG
            img.save(str(filepath), "PNG", optimize=True)

            file_size_kb = filepath.stat().st_size / 1024
            img_width, img_height = img.size

            return ToolResult(
                success=True,
                output=(
                    f"截图完成 — {context_info}\n"
                    f"  分辨率: {img_width} x {img_height}\n"
                    f"  文件: {filepath}\n"
                    f"  大小: {file_size_kb:.1f} KB\n"
                    f"  （发送完成后请运行 cleanup_screenshots 清理临时文件）"
                ),
                metadata={
                    "filepath": str(filepath),
                    "filename": filename,
                    "size_kb": round(file_size_kb, 1),
                    "width": img_width,
                    "height": img_height,
                    "mode": mode,
                },
            )

        except Exception as e:
            return ToolResult(
                success=False, output="",
                error=f"截图失败: {type(e).__name__}: {e}",
            )


class ScreenshotCleanupTool(ToolInterface):
    """临时截图清理工具"""

    def get_name(self) -> str:
        return "cleanup_screenshots"

    def get_description(self) -> str:
        return (
            "清理临时目录中的所有截图文件。\n"
            "每次通过截图→发送邮件完成后，必须调用此工具清理临时文件，避免磁盘空间浪费。"
        )

    def get_parameters_schema(self) -> dict:
        return {"type": "object", "properties": {}, "required": []}

    def execute(self) -> ToolResult:
        """清理所有临时截图"""
        screenshot_dir = _get_screenshot_dir()

        if not screenshot_dir.exists():
            return ToolResult(success=True, output="临时截图目录不存在，无需清理。")

        files = list(screenshot_dir.glob("screenshot_*.png"))
        if not files:
            return ToolResult(success=True, output="没有需要清理的临时截图。")

        total_size = sum(f.stat().st_size for f in files)
        total_size_kb = total_size / 1024
        count = len(files)

        for f in files:
            try:
                f.unlink()
            except OSError:
                pass

        return ToolResult(
            success=True,
            output=f"已清理 {count} 个临时截图，释放 {total_size_kb:.1f} KB 磁盘空间。",
        )


# ---------------------------------------------------------------------------
# 全局实例
# ---------------------------------------------------------------------------
_capture_instance = ScreenCaptureTool()
_cleanup_instance = ScreenshotCleanupTool()

# ---------------------------------------------------------------------------
# LangChain @tool 兼容函数
# ---------------------------------------------------------------------------

@langchain_tool
def capture_screen(mode: str = "full") -> str:
    """
    截取当前电脑屏幕，保存为 PNG 图片。

    两种模式:
    - 'full': 截取整个屏幕
    - 'active_window': 仅截取当前活动窗口

    截图保存在系统临时目录。发送完成后务必调用 cleanup_screenshots 清理！

    使用场景:
    - 操作完成后截图确认结果
    - 用户想"看看电脑现在什么样"
    - 将截图通过邮件发送给用户

    参数:
        mode: 截图模式，'full'(全屏) 或 'active_window'(活动窗口)，默认 'full'
    """
    result = _capture_instance.execute(mode=mode)
    if result.success:
        return result.output
    return f"[失败] 截图失败: {result.error}"


@langchain_tool
def cleanup_screenshots() -> str:
    """
    清理所有临时截图文件。

    重要：每次截图并通过邮件发送完成后，务必调用此函数清理临时文件！
    截图保存在 %TEMP%\\MyAgent\\screenshots\\ 目录下。

    不需要参数。
    """
    result = _cleanup_instance.execute()
    return result.output
