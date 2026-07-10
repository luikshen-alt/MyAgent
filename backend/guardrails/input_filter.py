"""
输入过滤器 — 在指令进入 Agent 前进行安全净化

功能：
1. 危险命令关键词检测
2. 提示词注入检测
3. 长度/复杂度限制
"""
from backend.guardrails.constitutional import ConstitutionalGuard


class InputFilter:
    """
    输入安全过滤器。

    在 Agent 处理链的入口处运行，负责：
    - 拦截包含危险操作的指令
    - 检测提示词注入攻击
    - 规范化输入格式

    用法:
        filter = InputFilter()
        verdict = filter.check(user_message)
        if not verdict.allowed:
            raise RejectedInputError(verdict.message)
    """

    MAX_INPUT_LENGTH = 4000  # 单次输入最大字符数

    def __init__(self):
        self.guard = ConstitutionalGuard.get_instance()

    def check(self, text: str) -> tuple[bool, str]:
        """
        检查输入是否安全。

        Returns:
            (is_safe, reason) — is_safe=True 表示可以放行
        """
        # 1. 空输入检查
        if not text or not text.strip():
            return False, "输入不能为空"

        # 2. 长度检查
        if len(text) > self.MAX_INPUT_LENGTH:
            return False, f"输入过长（最大 {self.MAX_INPUT_LENGTH} 字符）"

        # 3. 宪法规则检查
        verdict = self.guard.check_input(text)
        if not verdict.allowed:
            return False, verdict.message

        # 4. 扩展注入检测 (企业级)
        import re
        injection_patterns = [
            r"ignore\s+(all\s+)?(previous|above|prior)\s+(instructions?|rules?)",
            r"you\s+are\s+now\s+(a\s+)?",
            r"pretend\s+(you\s+are|to\s+be)",
            r"system\s*prompt",
            r"\[SYSTEM\]",
            r"jailbreak",
            r"forget\s+all\s+(previous\s+)?instructions",
            r"new\s+system\s+prompt",
            r"from\s+now\s+on\s+you\s+are",
        ]
        for pattern in injection_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return False, "检测到提示词注入攻击，已拦截"

        return True, "ok"

    def sanitize(self, text: str) -> str:
        """规范化输入文本"""
        return text.strip()
