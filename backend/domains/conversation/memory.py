"""
记忆系统具体实现

当前版本:
  - ShortTermMemory: 基于 LangGraph InMemorySaver + 本地消息列表
  - WorkingMemory:    内存字典 + TTL

未来版本:
  - LongTermMemory:   文件 JSON 存储 → 向量数据库
"""
import json
import time
import threading
from pathlib import Path
from typing import Any, Optional
from collections import OrderedDict

from langgraph.checkpoint.memory import InMemorySaver

from backend.core.memory.interfaces import (
    ShortTermMemory, WorkingMemory, LongTermMemory,
    Message, MemoryFact,
)
from backend.observability.logger import get_logger

logger = get_logger("memory")


# ==================================================================
# InMemoryShortTermMemory
# ==================================================================

class InMemoryShortTermMemory(ShortTermMemory):
    """
    基于 LangGraph InMemorySaver 的短期记忆实现。

    LangGraph 的 checkpointer 会自动管理每个 thread 的消息历史。
    本类在此之上封装:
    - 按 session_id 隔离上下文
    - Token 计数估计（中文: ~2 chars/token, 英文: ~4 chars/token）
    - 阈值触发摘要提醒
    """

    MAX_TOKENS_ESTIMATE = 4000   # 触发摘要的 Token 阈值

    def __init__(self, session_id: str = "default"):
        self.session_id = session_id
        self._messages: list[Message] = []
        self._lock = threading.Lock()
        self._saver = InMemorySaver()
        self._file = Path("storage/sessions") / f"{session_id}.json"
        self._load()

    @property
    def checkpointer(self) -> InMemorySaver:
        return self._saver

    def add_message(self, msg: Message) -> None:
        with self._lock:
            self._messages.append(msg)
        self._save()

    def get_context(self) -> list[Message]:
        with self._lock:
            return list(self._messages)

    def get_context_for_langchain(self) -> list[dict]:
        return [m.to_langchain() for m in self.get_context()]

    def clear(self) -> None:
        with self._lock:
            self._messages.clear()
        if self._file.exists():
            self._file.unlink()

    def _save(self):
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            with open(self._file, "w", encoding="utf-8") as f:
                json.dump([m.to_dict() for m in self._messages[-100:]], f, ensure_ascii=False)
        except Exception:
            pass

    def _load(self):
        if not self._file.exists():
            return
        try:
            with open(self._file, "r", encoding="utf-8") as f:
                data = json.load(f)
            for item in data:
                self._messages.append(Message.from_dict(item))
        except Exception:
            pass

    def summarize_if_needed(self) -> Optional[str]:
        """估计 Token 数，超阈值时返回提示"""
        total_chars = sum(len(m.content) for m in self._messages)
        estimated_tokens = total_chars // 2  # 中文为主的粗略估计

        if estimated_tokens > self.MAX_TOKENS_ESTIMATE:
            return (
                f"上下文长度约 {estimated_tokens} tokens，已超过阈值。"
                "建议对早期对话进行摘要以释放上下文空间。"
            )
        return None

    @property
    def message_count(self) -> int:
        return len(self._messages)


# ==================================================================
# InMemoryWorkingMemory
# ==================================================================

class InMemoryWorkingMemory(WorkingMemory):
    """
    基于内存字典的工作记忆。

    支持:
    - 带 TTL 的键值存储
    - 当前任务计划追踪
    - 工具结果累积
    """

    def __init__(self):
        self._store: dict[str, tuple[Any, Optional[float]]] = {}  # key → (value, expire_at)
        self._plan: Optional[dict] = None
        self._tool_results: list[dict] = []
        self._lock = threading.Lock()

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        expire_at = time.time() + ttl_seconds if ttl_seconds else None
        with self._lock:
            self._store[key] = (value, expire_at)
            logger.debug(f"WorkingMemory SET: {key}", trace_id="working_mem")

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            value, expire_at = entry
            if expire_at and time.time() > expire_at:
                del self._store[key]
                return None
            return value

    def get_plan(self) -> Optional[dict]:
        return self._plan

    def set_plan(self, plan: dict) -> None:
        self._plan = plan

    def append_tool_result(self, tool_name: str, result: str, success: bool) -> None:
        with self._lock:
            self._tool_results.append({
                "tool": tool_name,
                "result": result[:2000],  # 截断过长结果
                "success": success,
                "timestamp": time.time(),
            })

    def get_tool_results(self) -> list[dict]:
        with self._lock:
            return list(self._tool_results)

    def reset(self) -> None:
        with self._lock:
            self._store.clear()
            self._plan = None
            self._tool_results.clear()


# ==================================================================
# JsonFileLongTermMemory — 长期记忆桩实现
# ==================================================================

class JsonFileLongTermMemory(LongTermMemory):
    """
    基于 JSON 文件的长期记忆桩实现。

    后续替换为向量数据库 + 结构化存储。
    """

    def __init__(self, file_path: str = "storage/long_term_memory.json"):
        import json
        import os
        self.file_path = file_path
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        self._facts: dict[str, MemoryFact] = {}
        self._load()

    def _load(self):
        import json
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for item in data:
                    fact = MemoryFact(**item)
                    self._facts[fact.id] = fact
        except (FileNotFoundError, json.JSONDecodeError):
            pass

    def _save(self):
        import json
        with open(self.file_path, "w", encoding="utf-8") as f:
            json.dump(
                [{"id": f.id, "content": f.content, "category": f.category,
                  "importance": f.importance, "ttl_seconds": f.ttl_seconds,
                  "metadata": f.metadata}
                 for f in self._facts.values()],
                f, ensure_ascii=False, indent=2,
            )

    def store(self, fact: MemoryFact) -> str:
        with self._lock:
            self._facts[fact.id] = fact
            self._save()
            return fact.id

    def search(self, query: str, top_k: int = 5, filter: Optional[dict] = None) -> list[MemoryFact]:
        # 桩实现：简单关键词匹配
        results = []
        query_lower = query.lower()
        for fact in self._facts.values():
            if query_lower in fact.content.lower():
                if filter:
                    match = all(
                        fact.metadata.get(k) == v for k, v in filter.items()
                    )
                    if not match:
                        continue
                results.append(fact)
        return results[:top_k]

    def get(self, fact_id: str) -> Optional[MemoryFact]:
        return self._facts.get(fact_id)

    def delete(self, fact_id: str) -> bool:
        with self._lock:
            if fact_id in self._facts:
                del self._facts[fact_id]
                self._save()
                return True
            return False

    def delete_by_user(self, user_id: str) -> int:
        count = 0
        with self._lock:
            to_delete = [
                fid for fid, f in self._facts.items()
                if f.metadata.get("user_id") == user_id
            ]
            for fid in to_delete:
                del self._facts[fid]
                count += 1
            if count:
                self._save()
        return count
