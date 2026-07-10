"""
宪法执行器 — 加载 machine-enforceable.yaml 规则并强制执行

此模块是安全护栏的核心，在请求进入和响应发出两个环节进行拦截。
"""
import re
import yaml
from pathlib import Path
from typing import Optional
from dataclasses import dataclass


@dataclass
class RuleVerdict:
    """规则判定结果"""
    allowed: bool
    action: str       # "deny" | "redact" | "warn" | "log"
    message: str
    sanitized_text: Optional[str] = None


class ConstitutionalGuard:
    """
    安全宪法执行器。

    在 Agent 处理链的两个关键节点介入：
    1. 输入阶段：检查用户指令是否包含危险操作
    2. 输出阶段：检查 Agent 回复是否泄露敏感信息

    规则定义在 constitution/machine-enforceable.yaml
    """

    _instance: Optional["ConstitutionalGuard"] = None

    def __init__(self, rules_path: Optional[str] = None):
        if rules_path is None:
            rules_path = Path(__file__).parent.parent.parent / "constitution" / "machine-enforceable.yaml"
        self.rules = self._load_rules(rules_path)

    @classmethod
    def get_instance(cls) -> "ConstitutionalGuard":
        """获取单例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load_rules(self, path) -> dict:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    # ------------------------------------------------------------------
    # 输入检查
    # ------------------------------------------------------------------

    def check_input(self, text: str) -> RuleVerdict:
        """
        检查用户输入是否合规。

        Returns:
            RuleVerdict — 如果 allowed=False，应拒绝该请求
        """
        for rule in self.rules.get("input_rules", []):
            for pattern in rule.get("patterns", []):
                if re.search(pattern, text, re.IGNORECASE):
                    return RuleVerdict(
                        allowed=False,
                        action=rule.get("action", "deny"),
                        message=rule.get("message", "输入违反安全规则"),
                    )
        return RuleVerdict(allowed=True, action="allow", message="")

    # ------------------------------------------------------------------
    # 输出检查
    # ------------------------------------------------------------------

    def check_output(self, text: str) -> RuleVerdict:
        """
        检查 Agent 输出是否包含敏感信息。

        会执行脱敏操作，将匹配的敏感模式替换为占位符。

        Returns:
            RuleVerdict — sanitized_text 字段包含脱敏后的文本
        """
        sanitized = text
        found = False

        for rule in self.rules.get("output_rules", []):
            for pattern in rule.get("patterns", []):
                if re.search(pattern, sanitized, re.IGNORECASE):
                    sanitized = re.sub(
                        pattern,
                        rule.get("replacement", "***REDACTED***"),
                        sanitized,
                        flags=re.IGNORECASE,
                    )
                    found = True

        return RuleVerdict(
            allowed=True,
            action="redact" if found else "allow",
            message="输出已脱敏" if found else "",
            sanitized_text=sanitized,
        )

    # ------------------------------------------------------------------
    # 运行时约束
    # ------------------------------------------------------------------

    def get_runtime_limit(self, key: str, default=None):
        """获取运行时约束值"""
        for rule in self.rules.get("runtime_rules", []):
            if rule.get("name") == key:
                return rule.get("value", default)
        return default
