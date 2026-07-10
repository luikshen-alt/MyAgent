"""
动作执行器接口

定义工具调用的抽象。所有工具必须实现 ToolInterface。
具体工具实现位于 tools/ 目录下。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class ToolResult:
    """工具执行结果"""
    success: bool
    output: str
    error: Optional[str] = None
    metadata: dict = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class ToolInterface(ABC):
    """
    工具接口 — 所有 Agent 工具必须实现此接口。

    工具是 Agent 的"手脚"，执行具体操作（运行命令、发送邮件等）。
    每个工具应该是无状态的、幂等的、安全的。
    """

    @abstractmethod
    def get_name(self) -> str:
        """返回工具的唯一名称，如 'run_system_command'"""
        ...

    @abstractmethod
    def get_description(self) -> str:
        """返回工具的功能描述，Agent 用此信息决定何时调用该工具"""
        ...

    @abstractmethod
    def get_parameters_schema(self) -> dict:
        """返回工具参数的 JSON Schema"""
        ...

    @abstractmethod
    def execute(self, **kwargs) -> ToolResult:
        """执行工具逻辑"""
        ...

    def validate_params(self, **kwargs) -> tuple[bool, Optional[str]]:
        """
        可选：参数校验。返回 (是否有效, 错误信息)。
        默认不做校验，子类可覆盖。
        """
        return True, None


class BaseExecutor(ABC):
    """
    执行器抽象 — 管理工具注册、查找和调用。

    负责：
    1. 维护工具注册表
    2. 工具调用前的安全检查
    3. 工具调用后的结果处理
    """

    @abstractmethod
    def register_tool(self, tool: ToolInterface) -> None:
        """注册一个工具"""
        ...

    @abstractmethod
    def get_tool(self, name: str) -> Optional[ToolInterface]:
        """按名称查找工具"""
        ...

    @abstractmethod
    def list_tools(self) -> list[ToolInterface]:
        """列出所有已注册工具"""
        ...

    @abstractmethod
    def execute_tool(self, name: str, **kwargs) -> ToolResult:
        """执行指定工具并返回结果"""
        ...
