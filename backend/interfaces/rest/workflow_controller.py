"""
工作流 REST API 控制器

端点:
  GET    /api/workflows              — 列出所有模板
  GET    /api/workflows/{id}         — 获取模板详情
  POST   /api/workflows              — 创建/更新模板
  DELETE /api/workflows/{id}         — 删除模板
  POST   /api/workflows/{id}/run     — 执行（SSE 流）
  POST   /api/workflows/run/{run_id}/continue — 继续/跳过/终止
  GET    /api/workflows/runs         — 执行历史
"""
import json

from fastapi import Request
from fastapi.responses import JSONResponse, StreamingResponse

import time
import uuid

from backend.domains.workflows.store import get_workflow_store
from backend.domains.workflows.models import Workflow
from backend.domains.workflows.engine import execute_workflow, continue_workflow, get_run_store
from backend.domains.workflows.recorder import get_recorder

_store = get_workflow_store()
_run_store = get_run_store()


# ------------------------------------------------------------------
# 模板 CRUD
# ------------------------------------------------------------------

async def list_all_workflows(request: Request):
    """GET /api/workflows"""
    try:
        workflows = _store.list_all()
        return {"success": True, "workflows": [w.to_dict() for w in workflows], "count": len(workflows)}
    except Exception as e:
        return JSONResponse({"success": False, "message": str(e)}, status_code=500)


async def get_workflow_detail(workflow_id: str):
    """GET /api/workflows/{id}"""
    w = _store.get(workflow_id)
    if not w:
        return JSONResponse({"success": False, "message": "工作流不存在"}, status_code=404)
    return {"success": True, "workflow": w.to_dict()}


async def create_or_update_workflow(request: Request):
    """POST /api/workflows — 创建或更新"""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"success": False, "message": "请求格式错误"}, status_code=400)

    wid = body.get("id", "").strip()
    name = (body.get("name") or "").strip()
    steps = body.get("steps", [])

    if not name:
        return JSONResponse({"success": False, "message": "工作流名称不能为空"}, status_code=400)

    # 校验步骤类型不为空
    for i, s in enumerate(steps):
        if not s.get("type", "").strip():
            return JSONResponse(
                {"success": False, "message": f"步骤 {i+1} 的类型不能为空，请重新编辑并选择操作类型"},
                status_code=400,
            )

    try:
        if wid:
            existing = _store.get(wid)
            if existing:
                w = _store.update(wid, name=name, steps=steps)
            else:
                w = Workflow.create(name=name, steps=steps)
                w.id = wid
                w = _store.create(w)
        else:
            existing = _store.get_by_name(name)
            if existing:
                w = _store.update(existing.id, name=name, steps=steps)
            else:
                w = Workflow.create(name=name, steps=steps)
                w = _store.create(w)
        return {"success": True, "workflow": w.to_dict()}
    except Exception as e:
        return JSONResponse({"success": False, "message": str(e)}, status_code=500)


async def delete_workflow_api(workflow_id: str):
    """DELETE /api/workflows/{id}"""
    if _store.delete(workflow_id):
        return {"success": True, "message": "已删除"}
    return JSONResponse({"success": False, "message": "工作流不存在"}, status_code=404)


# ------------------------------------------------------------------
# 执行
# ------------------------------------------------------------------

async def run_workflow_api(workflow_id: str, request: Request):
    """POST /api/workflows/{id}/run — SSE 流式执行"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    variables = body.get("variables", {})
    session_id = body.get("session_id", "")

    w = _store.get(workflow_id)
    if not w:
        return JSONResponse({"success": False, "message": "工作流不存在"}, status_code=404)

    async def event_gen():
        try:
            async for event in execute_workflow(w, variables, session_id=session_id):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type':'error','message':str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def continue_workflow_api(run_id: str, request: Request):
    """POST /api/workflows/run/{run_id}/continue"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    decision = body.get("decision", "retry")
    variable_updates = body.get("variables", None)

    async def event_gen():
        async for event in continue_workflow(run_id, decision, variable_updates):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def list_runs(request: Request):
    """GET /api/workflows/runs"""
    runs = _run_store.list_runs()
    return {"success": True, "runs": [r.to_dict() for r in runs], "count": len(runs)}


# ------------------------------------------------------------------
# 录制
# ------------------------------------------------------------------

async def start_recording(request: Request):
    """POST /api/workflows/record/start — 启动录制浏览器"""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"success": False, "message": "请求格式错误"}, status_code=400)

    name = (body.get("name") or "未命名工作流").strip()
    recording_id = f"rec_{int(time.time())}_{uuid.uuid4().hex[:4]}"

    recorder = get_recorder()
    result = recorder.start(recording_id)

    if result["success"]:
        return {"success": True, "recording_id": recording_id, "message": result["message"]}
    else:
        return JSONResponse({"success": False, "message": result["message"]}, status_code=400)


async def stop_recording(request: Request):
    """POST /api/workflows/record/stop — 停止录制，返回事件 JSON"""
    recorder = get_recorder()
    result = recorder.stop()

    if not result["success"]:
        return JSONResponse({"success": False, "message": result["message"]}, status_code=400)

    # AI 分析建议
    events = result["events"]
    analysis = await _analyze_events_with_llm(events)

    return {
        "success": True,
        "events": events,
        "event_count": len(events),
        "analysis": analysis,
    }


async def get_recording_status():
    """GET /api/workflows/record/status — 查询录制状态"""
    recorder = get_recorder()
    return {
        "success": True,
        "recording": recorder.is_recording,
        "recording_id": recorder.recording_id,
    }


# ------------------------------------------------------------------
# AI 分析
# ------------------------------------------------------------------

async def _analyze_events_with_llm(events: list) -> dict:
    """用 LLM 分析录制事件，建议变量和步骤优化"""
    if not events:
        return {"suggested_name": "", "variables": [], "steps": []}

    # 构建分析 prompt
    events_text = json.dumps(events, ensure_ascii=False, indent=2)
    prompt = f"""你是一个工作流分析助手。以下是用户在浏览器中录制的操作事件。

请分析这些事件并输出 JSON:

{{
  "suggested_name": "建议的工作流名称",
  "steps": [
    {{
      "order": 0,
      "type": "navigate|click|fill|wait|upload",
      "description": "人读描述",
      "selector": "CSS选择器（如果能推断）",
      "value": "参数值",
      "variable": false,
      "variable_name": "",
      "default_value": ""
    }}
  ],
  "variables": [
    {{"name": "变量名", "default_value": "建议默认值", "reason": "为什么这是变量"}}
  ],
  "suggestions": ["优化建议1", "优化建议2"]
}}

分析规则:
1. 合并相邻的同类事件
2. 导航事件通常不是变量
3. 输入框中的值如果是纯数字ID/密码/搜索词 → 可能是变量
4. 文件名/路径 → 变量
5. 选择器如果用了 nth-child 等不稳定选择器 → 在 suggestions 中警告
6. 建议名称用中文，如"教务系统提交作业"

录制事件:
{events_text[:3000]}

请只输出 JSON，不要其他内容。"""

    try:
        from backend.infrastructure.llm.deepseek_adapter import DeepSeekAdapter
        from backend.config.settings import Settings

        settings = Settings.get_instance()
        adapter = DeepSeekAdapter(
            api_key=settings.llm.api_key,
            model=settings.llm.model,
            temperature=0.1,
            max_tokens=2000,
        )
        llm = adapter.create_chat_model()
        resp = llm.invoke([{"role": "user", "content": prompt}])
        content = resp.content if hasattr(resp, "content") else str(resp)
        # 提取 JSON
        content = content.strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1]
            if content.endswith("```"):
                content = content[:-3]
        return json.loads(content)
    except Exception:
        # LLM 分析失败时，返回基本的事件列表
        steps = []
        for i, evt in enumerate(events):
            steps.append({
                "order": i,
                "type": evt.get("type", "click"),
                "description": evt.get("description", f"步骤 {i+1}"),
                "selector": evt.get("selector", ""),
                "value": evt.get("url", evt.get("value", "")),
                "variable": False,
                "variable_name": "",
                "default_value": "",
            })
        return {
            "suggested_name": "录制的操作",
            "steps": steps,
            "variables": [],
            "suggestions": ["AI 分析暂不可用，请手动编辑步骤"],
        }
