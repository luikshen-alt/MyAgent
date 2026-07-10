"""
对话管理器 — 多轮对话上下文维护

当前为简化实现（单轮对话，每次重置）。
未来可扩展为：
- 多轮对话记忆（滑动窗口）
- 上下文压缩
- 摘要生成
"""
from typing import Optional
from datetime import datetime


class ConversationManager:
    """
    对话会话管理器。

    职责:
    - 管理对话历史（当前保持最近 N 轮）
    - 会话生命周期管理
    - 上下文窗口控制

    注意: 当前版本 LangGraph create_agent 内部管理消息历史，
         此模块为未来扩展预留。
    """

    def __init__(self, max_history: int = 20):
        self.max_history = max_history
        self.sessions: dict[str, dict] = {}

    def create_session(self, session_id: str) -> dict:
        """创建新对话会话"""
        session = {
            "id": session_id,
            "created_at": datetime.now(),
            "messages": [],
            "metadata": {},
        }
        self.sessions[session_id] = session
        return session

    def get_session(self, session_id: str) -> Optional[dict]:
        """获取会话"""
        return self.sessions.get(session_id)

    def add_message(self, session_id: str, role: str, content: str) -> None:
        """添加消息到会话历史"""
        session = self.sessions.get(session_id)
        if session:
            session["messages"].append({
                "role": role,
                "content": content,
                "timestamp": datetime.now(),
            })
            # 保持窗口大小
            if len(session["messages"]) > self.max_history * 2:
                session["messages"] = session["messages"][-(self.max_history * 2):]

    def end_session(self, session_id: str) -> None:
        """结束会话"""
        self.sessions.pop(session_id, None)
