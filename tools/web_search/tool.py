"""
联网搜索工具 — 基于 DuckDuckGo
"""
from langchain_core.tools import tool as langchain_tool
from backend.core.executor.base import ToolInterface, ToolResult


class WebSearchTool(ToolInterface):
    def get_name(self) -> str: return "web_search"
    def get_description(self) -> str: return "联网搜索，返回标题+摘要+URL"

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "max_results": {"type": "integer", "description": "最多返回几条结果，默认5", "default": 5},
            },
            "required": ["query"],
        }

    def execute(self, query: str, max_results: int = 5) -> ToolResult:
        try:
            from ddgs import DDGS
            results = list(DDGS().text(query, max_results=max_results))
            if not results:
                return ToolResult(success=True, output=f"未找到与「{query}」相关的结果。")
            lines = [f"搜索「{query}」({len(results)} 条结果):"]
            for r in results:
                title = r.get("title", "无标题")[:60]
                body = r.get("body", "")[:120]
                href = r.get("href", "")
                lines.append(f"\n📎 {title}\n   {body}\n   {href}")
            return ToolResult(success=True, output="\n".join(lines))
        except Exception as e:
            return ToolResult(success=False, output="", error=f"搜索失败: {e}")


_tool = WebSearchTool()


@langchain_tool
def web_search(query: str, max_results: int = 5) -> str:
    """
    联网搜索，获取最新信息。

    使用场景:
    - 用户问"最新XX怎么样了"
    - 需要查实时信息时
    - 用户说"帮我搜一下XX"

    参数:
        query: 搜索关键词
        max_results: 返回结果数，默认5
    """
    r = _tool.execute(query=query, max_results=max_results)
    return r.output if r.success else f"[失败] {r.error}"
