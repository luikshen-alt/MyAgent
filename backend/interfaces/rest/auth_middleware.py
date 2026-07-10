"""
API Token 认证中间件
"""
import os
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

# 白名单路径（无需认证）
PUBLIC_PATHS = {"/api/health", "/", "/favicon.ico"}

# 从 .env 读取 Token，没有则使用默认值
API_TOKEN = os.getenv("API_TOKEN", "myagent-token-change-me")


class AuthMiddleware(BaseHTTPMiddleware):
    """简易 Token 认证中间件"""

    async def dispatch(self, request: Request, call_next):
        # 公开路径跳过
        if request.url.path in PUBLIC_PATHS or not request.url.path.startswith("/api/"):
            return await call_next(request)

        # MCP 端点也跳过（内部调用或可配置）
        if request.url.path.startswith("/api/mcp/"):
            return await call_next(request)

        # 检查 Token
        token = request.headers.get("X-API-Token", "")
        if token != API_TOKEN:
            return JSONResponse(
                {"success": False, "message": "未授权: 缺少有效的 API Token"},
                status_code=401,
            )
        return await call_next(request)


def get_api_token() -> str:
    return API_TOKEN
