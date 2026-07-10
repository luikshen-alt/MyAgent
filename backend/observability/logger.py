"""
结构化日志模块

提供统一的日志格式，包含 trace_id 用于链路追踪。
"""
import logging
import uuid
import sys


class TraceLogger:
    """带追踪 ID 的结构化日志器"""

    def __init__(self, name: str = "pc-agent"):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.DEBUG)

        if not self.logger.handlers:
            handler = logging.StreamHandler(sys.stdout)
            handler.setFormatter(logging.Formatter(
                "[%(asctime)s] [%(levelname)s] [%(trace_id)s] %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            ))
            self.logger.addHandler(handler)

    def _log(self, level: int, msg: str, **kwargs):
        trace_id = kwargs.pop("trace_id", str(uuid.uuid4())[:8])
        extra = {"trace_id": trace_id}
        self.logger.log(level, msg, extra=extra)

    def info(self, msg: str, **kwargs):
        self._log(logging.INFO, msg, **kwargs)

    def warn(self, msg: str, **kwargs):
        self._log(logging.WARNING, msg, **kwargs)

    def error(self, msg: str, **kwargs):
        self._log(logging.ERROR, msg, **kwargs)

    def debug(self, msg: str, **kwargs):
        self._log(logging.DEBUG, msg, **kwargs)


_logger_instance = None


def get_logger(name: str = "pc-agent") -> TraceLogger:
    global _logger_instance
    if _logger_instance is None:
        _logger_instance = TraceLogger(name)
    return _logger_instance
