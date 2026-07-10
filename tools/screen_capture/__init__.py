"""
屏幕截图工具 — 导出 ScreenCaptureTool, ScreenshotCleanupTool 类与 capture_screen, cleanup_screenshots 函数
"""
from tools.screen_capture.tool import (
    ScreenCaptureTool,
    ScreenshotCleanupTool,
    capture_screen,
    cleanup_screenshots,
)

__all__ = [
    "ScreenCaptureTool",
    "ScreenshotCleanupTool",
    "capture_screen",
    "cleanup_screenshots",
]
