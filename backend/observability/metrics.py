"""
业务指标模块 (Prometheus)

当前为桩实现。后续可集成 prometheus_client。
"""


class MetricsCollector:
    """指标收集器桩 — 后续替换为 Prometheus 实现"""

    def increment(self, name: str, value: int = 1, tags: dict = None):
        pass

    def gauge(self, name: str, value: float, tags: dict = None):
        pass

    def histogram(self, name: str, value: float, tags: dict = None):
        pass
