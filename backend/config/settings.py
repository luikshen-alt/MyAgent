"""
配置管理中心 — 统一加载所有配置源

配置优先级（从低到高）:
  1. YAML 默认值
  2. .env 环境变量
  3. 环境变量覆盖
"""
import os
import yaml
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.parent


@dataclass
class LLMConfig:
    """LLM 模型配置"""
    provider: str = "deepseek"
    model: str = "deepseek-chat"
    api_key: str = ""
    base_url: str = "https://api.deepseek.com"
    temperature: float = 0.3
    max_tokens: int = 4096
    timeout: int = 120


@dataclass
class SMTPConfig:
    """邮件发送配置"""
    server: str = "smtp.qq.com"
    port: int = 465
    email: str = ""
    password: str = ""


@dataclass
class SecurityConfig:
    """安全配置"""
    blocked_keywords: list = field(default_factory=lambda: [
        "format", "del /s", "rm -rf", "shutdown", "restart"
    ])
    allowed_directories: list = field(default_factory=list)
    max_iterations: int = 10
    command_timeout: int = 60


@dataclass
class ServerConfig:
    """服务配置"""
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list = field(default_factory=lambda: ["*"])


class Settings:
    """
    全局配置单例。

    加载顺序:
    1. 读取 backend/config/models.yaml 和 tools.yaml
    2. 读取项目根目录 .env 文件
    3. 应用环境变量覆盖
    """

    _instance: Optional["Settings"] = None

    def __init__(self):
        self.llm = LLMConfig()
        self.smtp = SMTPConfig()
        self.security = SecurityConfig()
        self.server = ServerConfig()
        self.tool_registry: dict = {}
        self.agent_profile: str = ""

        self._load_env()
        self._load_yaml_configs()

    @classmethod
    def get_instance(cls) -> "Settings":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load_env(self):
        """从 .env 文件和环境变量加载配置"""
        from dotenv import load_dotenv

        env_path = PROJECT_ROOT / ".env"
        if env_path.exists():
            load_dotenv(env_path)

        # LLM
        self.llm.api_key = os.getenv("DEEPSEEK_API_KEY", self.llm.api_key)
        self.llm.model = os.getenv("DEEPSEEK_MODEL", self.llm.model)

        # SMTP
        self.smtp.server = os.getenv("SMTP_SERVER", self.smtp.server)
        self.smtp.port = int(os.getenv("SMTP_PORT", str(self.smtp.port)))
        self.smtp.email = os.getenv("SENDER_EMAIL", self.smtp.email)
        self.smtp.password = os.getenv("SENDER_PASSWORD", self.smtp.password)

        # Security
        blocked = os.getenv("BLOCKED_KEYWORDS", "")
        if blocked:
            self.security.blocked_keywords = [k.strip() for k in blocked.split(",") if k.strip()]
        allowed = os.getenv("ALLOWED_DIRECTORIES", "")
        if allowed:
            self.security.allowed_directories = [d.strip() for d in allowed.split(",") if d.strip()]

    def _load_yaml_configs(self):
        """加载 YAML 配置文件"""
        config_dir = Path(__file__).parent

        # 加载 models.yaml
        models_path = config_dir / "models.yaml"
        if models_path.exists():
            with open(models_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                if data:
                    self.llm.temperature = data.get("temperature", self.llm.temperature)
                    self.llm.max_tokens = data.get("max_tokens", self.llm.max_tokens)

        # 加载 tools.yaml
        tools_path = config_dir / "tools.yaml"
        if tools_path.exists():
            with open(tools_path, "r", encoding="utf-8") as f:
                self.tool_registry = yaml.safe_load(f) or {}

        # 加载 agent profile
        profile_path = config_dir / "agent_profiles" / "pc_agent.yaml"
        if profile_path.exists():
            with open(profile_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                if data and "system_prompt" in data:
                    self.agent_profile = data["system_prompt"]

    @classmethod
    def reset(cls):
        """重置单例（测试用）"""
        cls._instance = None
