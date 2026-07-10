"""
网页交互工具 — Agent 浏览器操作
"""
from tools.web_interaction.tool import (
    WebInteractionTool,
    web_navigate, web_fill, web_click, web_upload,
    web_read, web_screenshot, web_wait,
    web_save_login, web_clear_login, web_show_browser, web_close_browser,
    web_get_elements, web_click_ref, web_fill_ref, web_click_xy,
    web_wait_user_click, web_pick_file,
)

__all__ = [
    "WebInteractionTool",
    "web_navigate", "web_fill", "web_click", "web_upload",
    "web_read", "web_screenshot", "web_wait",
    "web_save_login", "web_clear_login", "web_show_browser", "web_close_browser",
    "web_get_elements", "web_click_ref", "web_fill_ref", "web_click_xy",
    "web_wait_user_click", "web_pick_file",
]
