"""
速率限制 + 成本硬上限 — 防止 API 费用失控
"""
import time
import threading
from collections import defaultdict

from backend.observability.token_tracker import TokenTracker

# 硬上限配置
HOURLY_COST_LIMIT = 5.0     # ¥5/小时
DAILY_COST_LIMIT = 50.0     # ¥50/天
PER_SESSION_TOKENS = 100000  # 单会话 10 万 Token
PER_REQUEST_TOKENS = 20000   # 单次请求 2 万 Token

class RateLimiter:
    """单例 — 速率限制器"""
    _instance = None

    def __init__(self):
        self._lock = threading.Lock()
        # 每小时计数 (timestamp → session_id → cost)
        self._hourly: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        # 每日计数
        self._daily: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))

    @classmethod
    def get(cls) -> "RateLimiter":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def check(self, session_id: str) -> tuple:
        """
        检查是否超过限制。返回 (allowed, reason)
        """
        tracker = TokenTracker.get()
        stats = tracker.get_session_stats(session_id)
        now = time.time()
        hour_key = int(now / 3600)
        day_key = time.strftime("%Y-%m-%d", time.localtime(now))

        with self._lock:
            # 1. 单会话 Token 上限
            if stats["total_tokens"] > PER_SESSION_TOKENS:
                return False, f"会话 Token 超限 ({stats['total_tokens']}/{PER_SESSION_TOKENS})"

            # 2. 单次请求 Token 上限
            if stats.get("last_request_tokens", 0) > PER_REQUEST_TOKENS:
                return False, f"单次请求 Token 超限"

            # 3. 小时成本上限
            hourly_cost = self._hourly[hour_key].get(session_id, 0)
            if hourly_cost > HOURLY_COST_LIMIT:
                return False, f"小时成本 ¥{HOURLY_COST_LIMIT} 已达上限"

            # 4. 日成本上限
            daily_cost = self._daily[day_key].get(session_id, 0)
            if daily_cost > DAILY_COST_LIMIT:
                return False, f"日成本 ¥{DAILY_COST_LIMIT} 已达上限"

        return True, ""

    def record(self, session_id: str, cost: float):
        now = time.time()
        hour_key = int(now / 3600)
        day_key = time.strftime("%Y-%m-%d", time.localtime(now))
        with self._lock:
            self._hourly[hour_key][session_id] += cost
            self._daily[day_key][session_id] += cost
