"""
输出过滤器 — 在 Agent 回复返回给用户前进行安全脱敏

功能：
1. API Key / 密码脱敏
2. 敏感路径隐藏
3. 输出长度截断
"""
from backend.guardrails.constitutional import ConstitutionalGuard


class OutputFilter:
    """
    输出安全过滤器。

    在 Agent 回复发送给用户之前运行，负责脱敏和安全检查。

    用法:
        filter = OutputFilter()
        safe_output = filter.sanitize(agent_response)
    """

    MAX_OUTPUT_LENGTH = 8000  # 单次输出最大字符数

    def __init__(self):
        self.guard = ConstitutionalGuard.get_instance()

    def sanitize(self, text: str) -> str:
        """
        对 Agent 输出进行安全处理。

        Returns:
            脱敏后的安全文本
        """
        # 1. 宪法规则检查（脱敏）
        verdict = self.guard.check_output(text)
        if verdict.sanitized_text is not None:
            text = verdict.sanitized_text

        # 2. 长度截断
        if len(text) > self.MAX_OUTPUT_LENGTH:
            text = text[: self.MAX_OUTPUT_LENGTH] + "\n\n[输出过长，已截断]"

        return text
