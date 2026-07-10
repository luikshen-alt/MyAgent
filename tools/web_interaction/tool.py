"""
网页交互工具 — 7 个核心 @tool + 辅助工具
"""
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Optional

from langchain_core.tools import tool as langchain_tool

from backend.core.executor.base import ToolInterface, ToolResult
from tools.web_interaction.browser_manager import get_browser

_tool_instance = None


def _get_tool():
    global _tool_instance
    if _tool_instance is None:
        _tool_instance = WebInteractionTool()
    return _tool_instance


class WebInteractionTool(ToolInterface):
    def get_name(self) -> str: return "web_interaction"
    def get_description(self) -> str: return "操控浏览器完成网页操作"

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["navigate","fill","click","upload","read","screenshot","wait","get_elements","click_xy","fill_ref","click_ref","show_browser"]},
                "url": {"type": "string"}, "selector": {"type": "string"}, "ref": {"type": "string"},
                "value": {"type": "string"}, "x": {"type": "integer"}, "y": {"type": "integer"},
                "file_path": {"type": "string"},
            },
            "required": ["action"],
        }

    def execute(self, action: str, **kwargs) -> ToolResult:
        try:
            b = get_browser()
            if action == "navigate":
                r = b.navigate(kwargs.get("url", ""))
                return ToolResult(success=True, output=r)
            elif action == "get_elements":
                r = b.get_elements()
                return ToolResult(success=True, output=r)
            elif action == "fill":
                ref = kwargs.get("ref", ""); sel = kwargs.get("selector", ""); val = kwargs.get("value", "")
                if ref: r = b.fill_ref(ref, val)
                elif sel: r = b.fill_selector(sel, val)
                else: return ToolResult(success=False, output="", error="请提供 ref 或 selector")
                return ToolResult(success=True, output=r)
            elif action == "click":
                ref = kwargs.get("ref", ""); sel = kwargs.get("selector", "")
                if ref: r = b.click_ref(ref)
                elif sel: r = b.click_selector(sel)
                else: return ToolResult(success=False, output="", error="请提供 ref 或 selector")
                return ToolResult(success=True, output=r)
            elif action == "fill_ref":
                r = b.fill_ref(kwargs.get("ref", ""), kwargs.get("value", ""))
                return ToolResult(success=True, output=r)
            elif action == "click_ref":
                r = b.click_ref(kwargs.get("ref", ""))
                return ToolResult(success=True, output=r)
            elif action == "click_xy":
                r = b.click_xy(int(kwargs.get("x", 0)), int(kwargs.get("y", 0)))
                return ToolResult(success=True, output=r)
            elif action == "upload":
                r = b.upload_file(kwargs.get("selector", ""), kwargs.get("file_path", ""))
                return ToolResult(success=True, output=r)
            elif action == "read":
                r = b.read_page(kwargs.get("selector", "body"))
                return ToolResult(success=True, output=r)
            elif action == "screenshot":
                path = str(Path(tempfile.gettempdir()) / "MyAgent" / "screenshots" / f"web_{int(time.time())}.png")
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                r = b.screenshot(path)
                return ToolResult(success=True, output=f"截图: {r}", metadata={"filepath": r, "filename": Path(r).name})
            elif action == "wait":
                r = b.wait_for(kwargs.get("selector", ""))
                return ToolResult(success=True, output=r)
            elif action == "show_browser":
                b.set_visible(True)
                return ToolResult(success=True, output="浏览器窗口已显示")
            else:
                return ToolResult(success=False, output="", error=f"不支持: {action}")
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e)[:300])


# ============ @tool 函数 ============

@langchain_tool
def web_navigate(url: str) -> str:
    """打开网页。参数 url: 网址"""
    r = _get_tool().execute("navigate", url=url)
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_get_elements() -> str:
    """获取页面所有可交互元素（ref/tag/text）"""
    r = _get_tool().execute("get_elements")
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_fill(selector: str = "", ref: str = "", value: str = "") -> str:
    """填写输入框。ref 优先，selector 备选"""
    r = _get_tool().execute("fill", selector=selector, ref=ref, value=value)
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_click(selector: str = "", ref: str = "") -> str:
    """点击元素。ref 优先，selector 备选"""
    r = _get_tool().execute("click", selector=selector, ref=ref)
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_fill_ref(ref: str, value: str) -> str:
    """通过 ref ID 填写输入框"""
    r = _get_tool().execute("fill_ref", ref=ref, value=value)
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_click_ref(ref: str) -> str:
    """通过 ref ID 点击元素"""
    r = _get_tool().execute("click_ref", ref=ref)
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_click_xy(x: int, y: int) -> str:
    """坐标点击"""
    r = _get_tool().execute("click_xy", x=x, y=y)
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_pick_file(file_path: str) -> str:
    """
    直接往页面上的文件上传控件注入文件路径。绕过系统文件对话框！
    不需要点击任何按钮，直接选择文件。

    使用场景:
    - QQ邮箱上传附件
    - 教务系统上传作业
    - 任何需要选择本地文件的地方

    参数:
        file_path: 本地文件完整路径
    """
    b = get_browser()
    try:
        r = b.pick_file(file_path)
        return r
    except Exception as e:
        return f"[失败] {e}"


@langchain_tool
def web_upload(selector: str, file_path: str) -> str:
    """上传文件"""
    r = _get_tool().execute("upload", selector=selector, file_path=file_path)
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_read(selector: str = "body") -> str:
    """读取页面文字"""
    r = _get_tool().execute("read", selector=selector)
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_screenshot() -> str:
    """截取浏览器页面"""
    r = _get_tool().execute("screenshot")
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_wait(selector: str = "") -> str:
    """等待元素出现"""
    r = _get_tool().execute("wait", selector=selector)
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_show_browser() -> str:
    """让浏览器窗口显示出来（教学模式开始调用）"""
    r = _get_tool().execute("show_browser")
    return r.output if r.success else f"[失败] {r.error}"

@langchain_tool
def web_save_login() -> str:
    """保存登录态"""
    b = get_browser()
    return "登录状态已保存" if b.save_state() else "[失败] 保存失败"

@langchain_tool
def web_close_browser() -> str:
    """关闭浏览器窗口，释放资源。保存工作流后调用。"""
    b = get_browser()
    b.close()
    return "浏览器已关闭"


@langchain_tool
def web_clear_login() -> str:
    """清除登录态"""
    get_browser().clear_state()
    return "登录状态已清除"

@langchain_tool
def web_wait_user_click() -> str:
    """等待用户在浏览器中点击，一次性返回元素内部标识（ref+tag+text+id+class）。
    用户点击后立刻响应，不轮询。永不返回坐标。"""
    b = get_browser()
    if not b.is_alive: return "[失败] 浏览器未启动"
    try:
        result = b._submit("_wait_user_click")  # 一次调用，后台等待
        if not result:
            return "[超时] 60秒未检测到点击"
        import json as _json
        d = _json.loads(result)
        if d.get("error"):
            return f"[{d['error']}] {d.get('hint','')}"
        if d.get("ref"):
            fp = d.get("fp", {})
            return (
                f"用户点击了 #{d['ref']}（{d.get('match','')}匹配）:\n"
                f"  tag={d['tag']} text=\"{d['text']}\" id=\"{fp.get('id','')}\" class=\"{fp.get('class','')[:60]}\"\n"
                f"  父元素: {fp.get('parent_tag','')}#{fp.get('parent_id','')}.{fp.get('parent_class','')[:40]}\n"
                f"  → 用 web_click_ref(ref='{d['ref']}') 定位"
            )
        else:
            fp = d.get("fp", {})
            return (
                f"用户点击了 [{d['tag']}] \"{d['text']}\"（无ref）:\n"
                f"  元素指纹: id=\"{fp.get('id','')}\" class=\"{fp.get('class','')[:60]}\"\n"
                f"  → 用 web_click(text=\"{d['text']}\", tag=\"{d['tag']}\") 定位"
            )
    except Exception as e:
        return f"[失败] {e}"
