"""
记忆系统抽象接口 — 企业级三层记忆模型

三层记忆:
  ShortTermMemory  — 对话上下文（滑动窗口、Token 计数、自动摘要）
  WorkingMemory    — 任务状态机（带 TTL 的命名空间字典）
  LongTermMemory   — 用户知识库（向量检索 + 结构化过滤 + 加密）

所有 domain 层代码只依赖这些接口，不关心底层存储。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum


# ------------------------------------------------------------------
# 通用数据类型
# ------------------------------------------------------------------

class MemoryType(Enum):
    SHORT_TERM = "short_term"
    WORKING = "working"
    LONG_TERM = "long_term"


@dataclass
class Message:
    """标准化消息，屏蔽底层 chat model 差异"""
    role: str           # "user" | "assistant" | "system" | "tool"
    content: str
    metadata: dict = field(default_factory=dict)

    @classmethod
    def user(cls, content: str, **meta) -> "Message":
        return cls(role="user", content=content, metadata=meta)

    @classmethod
    def assistant(cls, content: str, **meta) -> "Message":
        return cls(role="assistant", content=content, metadata=meta)

    @classmethod
    def tool(cls, content: str, tool_name: str = "", **meta) -> "Message":
        return cls(role="tool", content=content, metadata={"tool_name": tool_name, **meta})

    def to_langchain(self) -> dict:
        return {"role": self.role, "content": self.content}

    def to_dict(self) -> dict:
        return {"role": self.role, "content": self.content, "metadata": self.metadata}

    @classmethod
    def from_dict(cls, data: dict) -> "Message":
        return cls(role=data.get("role", "user"), content=data.get("content", ""), metadata=data.get("metadata", {}))


@dataclass
class MemoryFact:
    """长期记忆中的事实单元"""
    id: str
    content: str
    category: str = "general"
    importance: float = 0.5      # 0-1 重要性评分
    ttl_seconds: Optional[int] = None  # None = 永不过期
    metadata: dict = field(default_factory=dict)


# ------------------------------------------------------------------
# ShortTermMemory — 短期记忆接口
# ------------------------------------------------------------------

class ShortTermMemory(ABC):
    """
    对话上下文记忆。

    职责:
    - 维护最近 N 轮对话消息
    - 支持 Token 计数，超限时触发自动摘要
    - 提供 get_context() 供 Agent 拼接上下文
    """

    @abstractmethod
    def add_message(self, msg: Message) -> None:
        """添加一条消息到上下文"""
        ...

    @abstractmethod
    def get_context(self) -> list[Message]:
        """获取当前对话上下文（最近的消息列表）"""
        ...

    @abstractmethod
    def get_context_for_langchain(self) -> list[dict]:
        """获取 LangChain 兼容格式的消息列表"""
        ...

    @abstractmethod
    def clear(self) -> None:
        """清空上下文"""
        ...

    @abstractmethod
    def summarize_if_needed(self) -> Optional[str]:
        """
        如果上下文超过 Token 阈值，自动生成摘要。
        返回摘要文本（如果生成了），否则 None。
        """
        ...


# ------------------------------------------------------------------
# WorkingMemory — 工作记忆接口
# ------------------------------------------------------------------

class WorkingMemory(ABC):
    """
    任务执行状态记忆。

    职责:
    - 记住当前任务的目标和中间步骤
    - 缓存工具执行结果，避免重复调用
    - 支持 TTL 自动清理
    """

    @abstractmethod
    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        """写入一个键值对，可选 TTL"""
        ...

    @abstractmethod
    def get(self, key: str) -> Optional[Any]:
        """读取键值，过期返回 None"""
        ...

    @abstractmethod
    def get_plan(self) -> Optional[dict]:
        """获取当前任务计划"""
        ...

    @abstractmethod
    def set_plan(self, plan: dict) -> None:
        """设置当前任务计划"""
        ...

    @abstractmethod
    def append_tool_result(self, tool_name: str, result: str, success: bool) -> None:
        """记录工具执行结果"""
        ...

    @abstractmethod
    def get_tool_results(self) -> list[dict]:
        """获取当前任务所有工具结果"""
        ...

    @abstractmethod
    def reset(self) -> None:
        """重置工作记忆"""
        ...


# ------------------------------------------------------------------
# LongTermMemory — 长期记忆接口
# ------------------------------------------------------------------

class LongTermMemory(ABC):
    """
    用户知识与历史记忆。

    职责:
    - 存储用户偏好、历史决策、事实知识
    - 语义检索 + 元数据过滤
    - 支持遗忘权（按 user_id 硬删除）
    - 落库前加密（未来扩展）
    """

    @abstractmethod
    def store(self, fact: MemoryFact) -> str:
        """存储一条事实，返回事实 ID"""
        ...

    @abstractmethod
    def search(
        self,
        query: str,
        top_k: int = 5,
        filter: Optional[dict] = None,
    ) -> list[MemoryFact]:
        """语义检索 + 元数据过滤"""
        ...

    @abstractmethod
    def get(self, fact_id: str) -> Optional[MemoryFact]:
        """按 ID 获取事实"""
        ...

    @abstractmethod
    def delete(self, fact_id: str) -> bool:
        """删除单条事实"""
        ...

    @abstractmethod
    def delete_by_user(self, user_id: str) -> int:
        """按用户 ID 硬删除所有事实（遗忘权），返回删除数量"""
        ...
