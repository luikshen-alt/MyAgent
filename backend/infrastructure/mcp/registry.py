"""
MCP 工具注册中心 — 基于 tools.yaml 提供标准化的工具发现与调用

MCP 标准接口:
  tools/list → 返回所有已注册工具的 JSON Schema
  tools/call → 按名称调用工具，返回标准化结果

可扩展性:
  - 新增工具: 创建 tools/xxx/ → 加 tools.yaml → 自动发现
  - 删除工具: tools.yaml 中设置 enabled: false → 自动隐藏
  - 内置工具 + MCP 工具共存，同一个注册表
"""
import json
import yaml
from pathlib import Path
from typing import Any, Optional

from backend.core.executor.base import ToolResult


class MCPToolRegistry:
    """MCP 兼容的工具注册中心 — 单例"""

    _instance: Optional["MCPToolRegistry"] = None

    def __init__(self):
        self._tools: dict[str, dict] = {}  # name → {schema, handler}
        self._load_from_yaml()

    @classmethod
    def get(cls) -> "MCPToolRegistry":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ------------------------------------------------------------------
    # 工具发现 (MCP: tools/list)
    # ------------------------------------------------------------------

    def list_tools(self) -> list[dict]:
        """返回所有已启用工具的 MCP 标准描述"""
        result = []
        for name, info in self._tools.items():
            if not info.get("enabled", True):
                continue
            result.append({
                "name": name,
                "description": info.get("description", ""),
                "inputSchema": info.get("schema", {}),
            })
        return result

    def get_tool_schema(self, name: str) -> Optional[dict]:
        """获取单个工具的描述"""
        t = self._tools.get(name)
        if not t or not t.get("enabled", True):
            return None
        return {
            "name": name,
            "description": t.get("description", ""),
            "inputSchema": t.get("schema", {}),
        }

    # ------------------------------------------------------------------
    # 工具调用 (MCP: tools/call)
    # ------------------------------------------------------------------

    def call_tool(self, name: str, arguments: dict) -> ToolResult:
        """调用工具并返回标准化结果"""
        t = self._tools.get(name)
        if not t:
            return ToolResult(success=False, output="", error=f"工具不存在: {name}")
        if not t.get("enabled", True):
            return ToolResult(success=False, output="", error=f"工具已禁用: {name}")

        handler = t.get("handler")
        if not handler:
            return ToolResult(success=False, output="", error=f"工具无处理器: {name}")

        try:
            # 调用 @tool 函数
            result = handler.invoke(arguments)
            return ToolResult(
                success=True,
                output=str(result) if result else "完成",
            )
        except Exception as e:
            return ToolResult(
                success=False, output="",
                error=f"{type(e).__name__}: {str(e)[:200]}",
            )

    # ------------------------------------------------------------------
    # 从 tools.yaml 加载
    # ------------------------------------------------------------------

    def _load_from_yaml(self):
        """从 tools.yaml 读取工具列表，自动绑定 @tool 函数"""
        config_path = Path(__file__).parent.parent.parent / "config" / "tools.yaml"
        if not config_path.exists():
            return

        with open(config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        for entry in data.get("tools", []):
            name = entry.get("name", "")
            if not name:
                continue
            try:
                module_path = entry.get("module", "")
                func_name = name  # @tool 函数名与工具名一致

                # 动态导入 @tool 函数
                handler = self._import_tool(module_path, func_name)
                # 从 @tool 函数中提取 schema
                schema = self._extract_schema(handler) if handler else {}

                self._tools[name] = {
                    "description": entry.get("description", ""),
                    "enabled": entry.get("enabled", True),
                    "module": module_path,
                    "schema": schema,
                    "handler": handler,
                }
            except Exception:
                # 工具加载失败不阻塞启动
                self._tools[name] = {
                    "description": entry.get("description", ""),
                    "enabled": False,
                    "schema": {},
                    "handler": None,
                }

    @staticmethod
    def _import_tool(module_path: str, func_name: str):
        """动态导入 @tool 函数"""
        try:
            import importlib
            mod = importlib.import_module(module_path)
            return getattr(mod, func_name, None)
        except Exception:
            return None

    @staticmethod
    def _extract_schema(handler) -> dict:
        """从 @tool 函数提取 JSON Schema"""
        try:
            if hasattr(handler, 'args_schema'):
                return handler.args_schema.model_json_schema()
            if hasattr(handler, 'input_schema'):
                return handler.input_schema
        except Exception:
            pass
        # 从函数签名回退
        import inspect
        try:
            sig = inspect.signature(handler)
            props = {}
            required = []
            for pname, param in sig.parameters.items():
                if pname in ('self', 'cls', 'kwargs', 'args'):
                    continue
                prop = {"type": "string", "description": pname}
                if param.default is inspect.Parameter.empty:
                    required.append(pname)
                props[pname] = prop
            return {
                "type": "object",
                "properties": props,
                "required": required,
            }
        except Exception:
            return {"type": "object", "properties": {}}

    @property
    def tool_count(self) -> int:
        return len([t for t in self._tools.values() if t.get("enabled")])


def get_mcp_registry() -> MCPToolRegistry:
    return MCPToolRegistry.get()
