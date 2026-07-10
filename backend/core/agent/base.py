"""
Agent 抽象基类 — 定义所有 Agent 的通用接口

具体 Agent 实现位于 backend/domains/ 下
"""
from abc import ABC, abstractmethod
from typing import Any, Optional
from dataclasses import dataclass, field
from enum import Enum


class AgentStatus(Enum):
    IDLE = "idle"
    THINKING = "thinking"
    ACTING = "acting"
    DONE = "done"
    ERROR = "error"


@dataclass
class AgentState:
    """Agent 运行时状态"""
    status: AgentStatus = AgentStatus.IDLE
    messages: list = field(default_factory=list)
    current_task: Optional[str] = None
    iteration_count: int = 0
    tool_results: list = field(default_factory=list)


class BaseAgent(ABC):
    """
    Agent 抽象基类。

    所有 Agent 实现必须：
    1. 在 __init__ 中配置 LLM 和工具
    2. 实现 run() 方法
    3. 通过 state 属性暴露运行时状态
    """

    def __init__(self, name: str, description: str = ""):
        self.name = name
        self.description = description
        self.state = AgentState()

    @abstractmethod
    def run(self, instruction: str, **kwargs) -> str:
        """
        执行一条自然语言指令，返回结果文本。

        Args:
            instruction: 用户自然语言指令
            **kwargs: 额外上下文参数

        Returns:
            Agent 的文本回复
        """
        ...

    @abstractmethod
    def reset(self) -> None:
        """重置 Agent 状态（清空对话历史等）"""
        ...

    @property
    def status(self) -> AgentStatus:
        return self.state.status
