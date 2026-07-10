"""
Chat API Controller — 仅负责请求转发，零业务逻辑

职责：
1. 解析 HTTP 请求（支持 session_id）
2. 按会话管理 Agent 实例（每个 session 独立的记忆）
3. 返回 HTTP 响应
"""
import json
import time
import traceback
import uuid
import threading

import asyncio

from fastapi import Request
from fastapi.responses import JSONResponse, StreamingResponse

from backend.domains.task_execution.pc_agent import PCAgent
from tools.command_executor.tool import get_process_registry

# 会话级 Agent 注册表: session_id → PCAgent
_sessions: dict[str, PCAgent] = {}
_sessions_lock = threading.Lock()

# 会话过期时间（秒）：超过此时间未活动的会话自动清理
SESSION_TTL = 3600  # 1 小时


def _get_or_create_agent(session_id: str) -> PCAgent:
    """获取或创建指定会话的 Agent 实例"""
    with _sessions_lock:
        if session_id not in _sessions:
            _sessions[session_id] = PCAgent(session_id=session_id)
        return _sessions[session_id]


def _cleanup_expired_sessions():
    """清理过期会话"""
    # 简化实现：不做主动清理，后续可加定时任务
    pass


async def handle_chat(request: Request):
    """
    POST /api/chat

    请求体: { "message": "用户指令", "session_id": "可选" }
    响应体: {
        "success": bool,
        "reply": "Agent回复",
        "session_id": "会话ID",
        "memory": { "message_count": int },
        "timestamp": float
    }
    """
    try:
        # 多编码兼容
        try:
            body = await request.json()
        except UnicodeDecodeError:
            raw = await request.body()
            try:
                body = json.loads(raw.decode("gbk"))
            except Exception:
                body = json.loads(raw.decode("utf-8", errors="replace"))

        message = body.get("message", "").strip()
        session_id = body.get("session_id", "").strip()

        if not session_id:
            session_id = str(uuid.uuid4())[:8]

        if not message:
            return JSONResponse(
                {"success": False, "reply": "指令不能为空，请输入你想让我做的事情。",
                 "session_id": session_id},
                status_code=400,
            )

        # ★ 速率限制检查
        from backend.guardrails.rate_limiter import RateLimiter
        limiter = RateLimiter.get()
        allowed, reason = limiter.check(session_id)
        if not allowed:
            return JSONResponse(
                {"success": False, "reply": f"请求被限制: {reason}", "session_id": session_id},
                status_code=429,
            )

        agent = _get_or_create_agent(session_id)
        reply = agent.run(message)

        return {
            "success": True,
            "reply": reply,
            "session_id": session_id,
            "memory": agent.memory_stats,
            "timestamp": time.time(),
        }

    except json.JSONDecodeError:
        return JSONResponse(
            {"success": False, "reply": "请求格式错误，请发送 JSON 格式的数据。"},
            status_code=400,
        )
    except Exception as e:
        traceback.print_exc()
        err_msg = str(e)
        # 自动恢复：对话历史损坏时自动重置会话
        if "tool_calls" in err_msg and "tool messages" in err_msg:
            if session_id in _sessions:
                _sessions[session_id].reset()
            return JSONResponse(
                {"success": False,
                 "reply": "对话历史出现异常，已自动重置会话。请重新发送你的指令。",
                 "session_id": session_id},
                status_code=200,
            )
        return JSONResponse(
            {"success": False, "reply": f"服务内部错误: {err_msg}"},
            status_code=500,
        )


async def handle_chat_stream(request: Request):
    """
    POST /api/chat/stream — SSE 流式对话端点

    请求体: {"message": "...", "session_id": "...", "user_id": "..."(预留)}
    响应:  text/event-stream
    """
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            {"success": False, "reply": "请求格式错误"},
            status_code=400,
        )

    message = body.get("message", "").strip()
    session_id = body.get("session_id", "").strip()
    # user_id 预留多用户支持
    _user_id = body.get("user_id", "").strip() or None

    if not session_id:
        session_id = str(uuid.uuid4())[:8]
    if not message:
        return JSONResponse(
            {"success": False, "reply": "指令不能为空"},
            status_code=400,
        )

    agent = _get_or_create_agent(session_id)

    async def event_generator():
        try:
            async for event in agent.arun_stream(message, user_id=_user_id):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except asyncio.CancelledError:
            yield f"data: {json.dumps({'type': 'error', 'message': '操作已取消'}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


async def reset_session(request: Request):
    """
    POST /api/reset

    请求体: { "session_id": "xxx" }
    响应体: { "success": bool, "message": "xxx" }
    """
    try:
        body = await request.json()
        session_id = body.get("session_id", "").strip()

        if session_id and session_id in _sessions:
            _sessions[session_id].reset()
            return {"success": True, "message": f"会话 {session_id} 已重置"}
        return {"success": True, "message": "会话不存在或已过期"}

    except Exception as e:
        return JSONResponse(
            {"success": False, "message": f"重置失败: {str(e)}"},
            status_code=500,
        )


async def health_check():
    """GET /api/health — 健康检查"""
    return {"status": "ok", "timestamp": time.time()}


async def cancel_process(request: Request):
    """
    POST /api/cancel

    请求体: { "process_id": "proc_xxx" }
    响应体: { "success": bool, "message": "xxx" }
    """
    try:
        body = await request.json()
        pid = body.get("process_id", "").strip()

        if not pid:
            return JSONResponse(
                {"success": False, "message": "缺少 process_id"},
                status_code=400,
            )

        registry = get_process_registry()
        cancelled = registry.cancel(pid)

        if cancelled:
            return {"success": True, "message": f"已取消进程 {pid}"}
        else:
            return {"success": False, "message": f"进程 {pid} 已结束或不存在"}

    except Exception as e:
        return JSONResponse(
            {"success": False, "message": f"取消失败: {str(e)}"},
            status_code=500,
        )


async def list_processes():
    """GET /api/processes — 列出运行中的后台进程"""
    registry = get_process_registry()
    return {
        "running": registry.list_running(),
        "timestamp": time.time(),
    }
