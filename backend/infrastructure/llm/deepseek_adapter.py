"""
DeepSeek LLM 适配器

将 DeepSeek API 封装为 LangChain 兼容的 ChatModel。
DeepSeek API 与 OpenAI 接口兼容，底层使用 ChatOpenAI。
"""
from typing import Optional

from langchain_openai import ChatOpenAI


class DeepSeekAdapter:
    """
    DeepSeek 模型适配器。

    封装模型创建、参数校验和 fallback 逻辑。
    未来可扩展为支持多模型、负载均衡、重试等。

    可用模型:
        - deepseek-chat      (v3, 通用对话)
        - deepseek-reasoner  (r1, 推理增强)
        - deepseek-v4-pro    (v4 pro, 最新)
    """

    # DeepSeek API 兼容端点
    BASE_URL = "https://api.deepseek.com"

    # 支持的模型列表
    SUPPORTED_MODELS = frozenset({
        "deepseek-chat",
        "deepseek-reasoner",
        "deepseek-v4-pro",
    })

    def __init__(
        self,
        api_key: str,
        model: str = "deepseek-chat",
        temperature: float = 0.3,
        max_tokens: int = 4096,
        timeout: int = 120,
    ):
        self._validate_model(model)
        self.api_key = api_key
        self.model_name = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout

    @classmethod
    def _validate_model(cls, model: str) -> None:
        if model not in cls.SUPPORTED_MODELS:
            import warnings
            warnings.warn(
                f"Model '{model}' not in known supported list: {cls.SUPPORTED_MODELS}. "
                "Proceeding anyway, but may fail at runtime."
            )

    def create_chat_model(self, streaming: bool = False) -> ChatOpenAI:
        """
        创建 LangChain 兼容的 ChatModel 实例。

        Args:
            streaming: 是否启用流式输出（用于 SSE 实时推送）
        """
        return ChatOpenAI(
            model=self.model_name,
            api_key=self.api_key,
            base_url=self.BASE_URL,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout=self.timeout,
            streaming=streaming,
        )

    def get_model_info(self) -> dict:
        """返回当前模型配置信息（不含敏感数据）"""
        return {
            "model": self.model_name,
            "base_url": self.BASE_URL,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "timeout": self.timeout,
        }


def create_deepseek_model(
    api_key: str,
    model: str = "deepseek-chat",
    temperature: float = 0.3,
    max_tokens: int = 4096,
) -> ChatOpenAI:
    """
    便捷工厂函数：直接从参数创建 DeepSeek ChatModel。

    使用示例:
        llm = create_deepseek_model(
            api_key="sk-xxx",
            model="deepseek-chat",
        )
    """
    return DeepSeekAdapter(
        api_key=api_key,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
    ).create_chat_model()
