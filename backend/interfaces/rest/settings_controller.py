"""
用户设置 API — LLM + SMTP 配置
"""
import json
import os
import re
from pathlib import Path

from fastapi import Request
from fastapi.responses import JSONResponse

ENV_PATH = Path(__file__).parent.parent.parent.parent / ".env"


async def get_settings():
    """GET /api/settings — 获取当前配置（密码脱敏）"""
    from backend.config.settings import Settings
    s = Settings.get_instance()
    return {
        "success": True,
        "llm": {
            "api_key": _mask(s.llm.api_key),
            "model": s.llm.model,
        },
        "smtp": {
            "server": s.smtp.server,
            "port": s.smtp.port,
            "email": s.smtp.email,
            "password": _mask(s.smtp.password),
        },
    }


async def update_settings(request: Request):
    """PUT /api/settings — 更新配置并写入 .env 文件"""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"success": False, "message": "请求格式错误"}, status_code=400)

    changed = False

    # LLM 配置
    llm_key = (body.get("llm", {}).get("api_key") or "").strip()
    llm_model = (body.get("llm", {}).get("model") or "").strip()
    # SMTP 配置
    smtp_server = (body.get("smtp", {}).get("server") or "").strip()
    smtp_port = body.get("smtp", {}).get("port", 0)
    smtp_email = (body.get("smtp", {}).get("email") or "").strip()
    smtp_password = (body.get("smtp", {}).get("password") or "").strip()

    if not ENV_PATH.exists():
        return JSONResponse({"success": False, "message": ".env 文件不存在"}, status_code=500)

    try:
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines()
        _update_env_var(lines, "DEEPSEEK_API_KEY", llm_key)
        _update_env_var(lines, "DEEPSEEK_MODEL", llm_model)
        _update_env_var(lines, "SMTP_SERVER", smtp_server)
        _update_env_var(lines, "SMTP_PORT", str(smtp_port) if smtp_port else "")
        _update_env_var(lines, "SENDER_EMAIL", smtp_email)
        _update_env_var(lines, "SENDER_PASSWORD", smtp_password)
        ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
        changed = True
    except Exception as e:
        return JSONResponse({"success": False, "message": f"写入 .env 失败: {e}"}, status_code=500)

    # 重载配置
    if changed:
        try:
            from backend.config.settings import Settings
            Settings.reset()
            Settings.get_instance()
        except Exception:
            pass

    return {"success": True, "message": "设置已保存，重启后生效"}


def _update_env_var(lines: list, key: str, value: str):
    """更新或追加环境变量"""
    for i, line in enumerate(lines):
        if line.startswith(f"{key}=") or line.startswith(f"# {key}="):
            lines[i] = f"{key}={value}"
            return
    if value:
        lines.append(f"{key}={value}")


def _mask(value: str) -> str:
    """脱敏：只显示前后各3个字符"""
    if not value:
        return ""
    if len(value) <= 6:
        return value[0] + "***"
    return value[:3] + "***" + value[-3:]
