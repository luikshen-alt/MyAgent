"""
Token 用量 + 成本追踪（企业级可观测性）
"""
import json
import time
from pathlib import Path
from collections import defaultdict

# DeepSeek 定价 (CNY per 1M tokens)
PRICING = {
    "deepseek-v4-pro": {"input": 1.0, "output": 4.0},
    "deepseek-chat": {"input": 0.5, "output": 2.0},
    "deepseek-reasoner": {"input": 1.0, "output": 4.0},
}

class TokenTracker:
    """单例 — 追踪 Token + 延迟 + 成本"""
    _instance = None

    def __init__(self):
        self._sessions: dict[str, dict] = defaultdict(lambda: {
            "total_tokens": 0, "input_tokens": 0, "output_tokens": 0,
            "total_cost": 0.0, "tool_calls": 0, "messages": 0,
            "total_latency_ms": 0, "avg_latency_ms": 0,
            "min_latency_ms": 999999, "max_latency_ms": 0,
            "created_at": time.time(),
        })
        self._model = "deepseek-v4-pro"
        self._log_file = Path("storage/token_usage.jsonl")
        self._log_file.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def get(cls) -> "TokenTracker":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def set_model(self, model: str):
        self._model = model

    def record(self, session_id: str, input_tokens: int, output_tokens: int,
               tool_calls: int = 0, latency_ms: float = 0):
        """记录一次对话的 token 消耗 + 延迟"""
        s = self._sessions[session_id]
        pricing = PRICING.get(self._model, {"input": 1.0, "output": 4.0})
        input_cost = (input_tokens / 1_000_000) * pricing["input"]
        output_cost = (output_tokens / 1_000_000) * pricing["output"]

        s["input_tokens"] += input_tokens
        s["output_tokens"] += output_tokens
        s["total_tokens"] += input_tokens + output_tokens
        s["total_cost"] += input_cost + output_cost
        s["tool_calls"] += tool_calls
        s["messages"] += 1

        # 延迟统计
        if latency_ms > 0:
            s["total_latency_ms"] += latency_ms
            s["avg_latency_ms"] = s["total_latency_ms"] / s["messages"]
            s["min_latency_ms"] = min(s["min_latency_ms"], latency_ms)
            s["max_latency_ms"] = max(s["max_latency_ms"], latency_ms)

        # 写入日志
        with open(self._log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "session_id": session_id, "model": self._model,
                "input_tokens": input_tokens, "output_tokens": output_tokens,
                "cost": round(input_cost + output_cost, 6),
                "tool_calls": tool_calls,
                "timestamp": time.time(),
            }, ensure_ascii=False) + "\n")

    def get_session_stats(self, session_id: str) -> dict:
        """获取某会话的统计"""
        s = self._sessions.get(session_id, {})
        return {
            "session_id": session_id,
            "total_tokens": s.get("total_tokens", 0),
            "input_tokens": s.get("input_tokens", 0),
            "output_tokens": s.get("output_tokens", 0),
            "total_cost": round(s.get("total_cost", 0), 4),
            "tool_calls": s.get("tool_calls", 0),
            "messages": s.get("messages", 0),
            "avg_latency_ms": round(s.get("avg_latency_ms", 0), 0),
            "min_latency_ms": round(s.get("min_latency_ms", 0), 0),
            "max_latency_ms": round(s.get("max_latency_ms", 0), 0),
            "model": self._model,
        }

    def get_global_stats(self) -> dict:
        """获取全局统计"""
        total_tokens = sum(s["total_tokens"] for s in self._sessions.values())
        total_cost = sum(s["total_cost"] for s in self._sessions.values())
        total_calls = sum(s["tool_calls"] for s in self._sessions.values())
        return {
            "total_sessions": len(self._sessions),
            "total_tokens": total_tokens,
            "total_cost": round(total_cost, 4),
            "total_tool_calls": total_calls,
            "model": self._model,
        }

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """估算 token 数（中文 ~2 chars/token，英文 ~4 chars/token）"""
        if not text: return 0
        chinese = sum(1 for c in text if '一' <= c <= '鿿')
        other = len(text) - chinese
        return int(chinese / 1.5 + other / 4)
