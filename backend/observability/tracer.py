"""
企业级 Trace 日志 — 工具调用全记录 + 性能追踪
"""
import json
import time
import threading
from pathlib import Path


# OpenTelemetry 追踪（如已安装）
try:
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.resources import SERVICE_NAME, Resource

    resource = Resource(attributes={SERVICE_NAME: "myagent"})
    provider = TracerProvider(resource=resource)
    trace.set_tracer_provider(provider)
    OTel_Tracer = trace.get_tracer("myagent")
    HAS_OTEL = True
except ImportError:
    HAS_OTEL = False


class Tracer:
    """OpenTelemetry 追踪器"""
    def start_span(self, name: str) -> "Span":
        if HAS_OTEL:
            return OTelSpan(OTel_Tracer.start_span(name))
        return Span(name)


class OTelSpan:
    def __init__(self, span):
        self._span = span
    def __enter__(self): return self
    def __exit__(self, *args): self._span.end()
    def set_attribute(self, k, v): self._span.set_attribute(k, str(v)[:200])
    def add_event(self, n, a=None): self._span.add_event(n, attributes=a or {})


class Span:
    """无 OTel 时的桩实现"""
    def __init__(self, name: str):
        self.name = name
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def set_attribute(self, k, v): pass
    def add_event(self, n, a=None): pass


class AgentTracer:
    """单例 — 记录所有 Agent 操作轨迹"""
    _instance = None

    def __init__(self):
        self._log_dir = Path("storage/traces")
        self._log_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._current_trace: list[dict] = []
        self._session_id = ""

    @classmethod
    def get(cls) -> "AgentTracer":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def log_tool_call(self, tool_name: str, args: dict = None,
                      result: str = "", success: bool = True,
                      duration_ms: float = 0):
        self._current_trace.append({
            "tool": tool_name,
            "args": {k: str(v)[:200] for k, v in (args or {}).items()},
            "result": str(result)[:500],
            "success": success,
            "duration_ms": round(duration_ms, 1),
            "timestamp": time.time(),
        })

    def flush(self, session_id: str):
        if not self._current_trace: return
        fname = self._log_dir / f"trace_{session_id}_{int(time.time())}.jsonl"
        with self._lock:
            with open(fname, "a", encoding="utf-8") as f:
                for entry in self._current_trace:
                    entry["session"] = session_id
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._current_trace = []
