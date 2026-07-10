"""
工作流执行引擎 — 逐步执行 + 断点续跑 + SSE 事件流

支持:
- 逐步执行工作流模板
- 每步状态持久化（断点续跑）
- 失败重试 + 暂停等待用户决策
- SSE 事件流推送实时进度
"""
import asyncio
import time
from typing import AsyncIterator, Optional

from backend.domains.workflows.models import Workflow, WorkflowStep, WorkflowRun
from backend.domains.workflows.store import RunStore

# 导入工具函数（直接调用 .invoke()）
from tools.command_executor.tool import run_system_command
from tools.email_sender.tool import send_email_with_attachment
from tools.file_search.tool import search_files
from tools.screen_capture.tool import capture_screen
from tools.web_interaction.tool import (
    web_navigate, web_fill, web_click, web_upload, web_read, web_screenshot, web_wait,
    web_get_elements, web_click_ref, web_fill_ref, web_click_xy, web_pick_file,
)

# 步骤类型 → 工具函数映射
TOOL_MAP = {
    "command": run_system_command,
    "search": search_files,
    "email": send_email_with_attachment,
    "capture": capture_screen,
    "navigate": web_navigate,
    "click": web_click,
    "fill": web_fill,
    "upload": web_upload,
    "wait": web_wait,
    "read": web_read,
    "screenshot": web_screenshot,
    "pick_file": web_pick_file,
    "report": web_read,
    "get_elements": web_get_elements,
    "click_ref": web_click_ref,
    "fill_ref": web_fill_ref,
    "click_xy": web_click_xy,
}

_run_store = RunStore()


def get_run_store() -> RunStore:
    return _run_store


def _resolve_step_value(step: WorkflowStep, variable_values: dict) -> str:
    """解析步骤值：用变量值替换，或使用默认值"""
    if step.variable:
        if step.variable_name in variable_values:
            return variable_values[step.variable_name]
        if step.default_value:
            return step.default_value
        return ""
    return step.value


def _build_tool_params(step: WorkflowStep, variable_values: dict) -> dict:
    """根据步骤类型构建工具调用参数"""
    val = _resolve_step_value(step, variable_values)

    if step.type == "command":
        return {"command": val or step.value}
    elif step.type == "search":
        return {"query": val or step.value, "directory": "."}
    elif step.type == "email":
        # email 类型：value 格式为 "to_email|subject|body|attachment_path"
        parts = (val or step.value).split("|")
        return {
            "to_email": parts[0] if len(parts) > 0 else "",
            "subject": parts[1] if len(parts) > 1 else "",
            "body": parts[2] if len(parts) > 2 else "",
            "attachment_path": parts[3] if len(parts) > 3 else "",
        }
    elif step.type == "capture":
        mode = val or step.value or "full"
        return {"mode": mode}
    elif step.type == "navigate":
        return {"url": val or step.value}
    elif step.type == "fill":
        return {"selector": step.selector or step.value, "value": val or ""}
    elif step.type == "click":
        ref = getattr(step, 'ref', '') if hasattr(step, 'ref') else ''
        if ref:
            return {"ref": ref}
        return {"selector": step.selector or step.value or val}
    elif step.type == "fill":
        ref = getattr(step, 'ref', '') if hasattr(step, 'ref') else ''
        if ref:
            return {"ref": ref, "value": val or ""}
        return {"selector": step.selector or step.value, "value": val or ""}
    elif step.type == "click_xy":
        return {"x": step.x if hasattr(step, 'x') else 0, "y": step.y if hasattr(step, 'y') else 0}
    elif step.type == "upload":
        return {"selector": step.selector or step.value, "file_path": val}
    elif step.type == "wait":
        return {"selector": step.selector or step.value or val}
    elif step.type in ("read", "screenshot"):
        return {"selector": step.selector or ""}
    elif step.type == "pick_file":
        return {"file_path": val or step.value}
    else:
        return {"command": val or step.value}


async def execute_workflow(
    workflow: Workflow,
    variable_values: dict,
    session_id: str = "",
    run_id: Optional[str] = None,
    start_from_step: int = 0,
) -> AsyncIterator[dict]:
    """
    逐步执行工作流，yield SSE 事件。

    事件类型:
      {"type":"wf_start","workflow_name":"...","total_steps":N}
      {"type":"step_start","step":N,"name":"...","description":"..."}
      {"type":"step_done","step":N,"result":"..."}
      {"type":"step_error","step":N,"error":"..."}
      {"type":"wf_paused","step":N,"message":"...","run_id":"..."}
      {"type":"wf_done","run_id":"..."}
      {"type":"wf_cancelled","run_id":"..."}

    卡住时 yield wf_paused 事件，由调用方收集用户决策后通过 run_id 继续。
    """
    steps = []
    for s in workflow.steps:
        if isinstance(s, WorkflowStep):
            steps.append(s)
        else:
            steps.append(WorkflowStep.from_dict(s))
    steps.sort(key=lambda s: s.order)

    total = len(steps)
    if total == 0:
        yield {"type": "error", "message": "工作流没有步骤"}
        return

    # 创建或恢复 run
    run = None
    if run_id:
        run = _run_store.get_run(run_id)
    if not run:
        run = WorkflowRun.create(workflow, variable_values)
        _run_store.create_run(run)

    yield {
        "type": "wf_start",
        "workflow_name": workflow.name,
        "total_steps": total,
        "run_id": run.run_id,
    }

    for i in range(start_from_step, total):
        step = steps[i]
        run.current_step = i
        run.status = "running"
        run.updated_at = time.time()

        # 更新步骤状态
        if i < len(run.steps_status):
            run.steps_status[i]["status"] = "running"
        _run_store.update_run(run)

        # 确认检查
        if step.require_confirm:
            yield {
                "type": "wf_paused", "step": i,
                "message": f"步骤 {i+1}: {step.description}。确认执行？",
                "run_id": run.run_id, "reason": "confirm",
            }
            return  # 等待用户确认

        yield {
            "type": "step_start", "step": i, "total": total,
            "name": step.type, "description": step.description,
        }

        tool_func = TOOL_MAP.get(step.type)
        if not tool_func:
            msg = f"不支持的步骤类型: {step.type}"
            yield {"type": "step_error", "step": i, "error": msg}
            if i < len(run.steps_status):
                run.steps_status[i]["status"] = "failed"
                run.steps_status[i]["error"] = msg
            run.status = "paused"
            _run_store.update_run(run)
            yield {"type": "wf_paused", "step": i, "message": msg, "run_id": run.run_id, "reason": "error"}
            return

        # 执行（带重试）
        last_error = ""
        for attempt in range(step.retry_count):
            try:
                params = _build_tool_params(step, variable_values)
                result = await asyncio.wait_for(
                    asyncio.to_thread(tool_func.invoke, params),
                    timeout=step.timeout,
                )
                result_str = str(result) if result else "完成"

                if i < len(run.steps_status):
                    run.steps_status[i]["status"] = "done"
                run.updated_at = time.time()
                _run_store.update_run(run)

                yield {
                    "type": "step_done", "step": i,
                    "result": result_str[:500],
                    "output": step.output,  # 是否为输出到对话
                }
                last_error = ""
                break

            except asyncio.TimeoutError:
                last_error = f"超时（{step.timeout}秒）"
            except Exception as e:
                last_error = f"{type(e).__name__}: {str(e)}"

            if attempt < step.retry_count - 1:
                await asyncio.sleep(2)

        if last_error:
            yield {"type": "step_error", "step": i, "error": last_error}
            if i < len(run.steps_status):
                run.steps_status[i]["status"] = "failed"
                run.steps_status[i]["error"] = last_error
            run.status = "paused"
            _run_store.update_run(run)
            yield {
                "type": "wf_paused", "step": i,
                "message": f"步骤 {i+1} 失败: {last_error}",
                "run_id": run.run_id, "reason": "error",
            }
            return

    # 全部完成
    run.status = "completed"
    run.current_step = total
    run.updated_at = time.time()
    _run_store.update_run(run)
    yield {"type": "wf_done", "run_id": run.run_id, "workflow_name": workflow.name}


async def continue_workflow(
    run_id: str,
    decision: str,  # "retry" | "skip" | "stop"
    variable_updates: dict = None,
) -> AsyncIterator[dict]:
    """
    继续/跳过/终止卡住的工作流。

    decision:
      - "retry": 从当前步骤重试
      - "skip": 跳过当前步骤，继续下一步
      - "stop": 终止工作流
    """
    run = _run_store.get_run(run_id)
    if not run:
        yield {"type": "error", "message": f"执行实例不存在: {run_id}"}
        return

    if decision == "stop":
        run.status = "cancelled"
        _run_store.update_run(run)
        yield {"type": "wf_cancelled", "run_id": run_id}
        return

    # 获取工作流
    from backend.domains.workflows.store import WorkflowStore
    wf_store = WorkflowStore()
    workflow = wf_store.get(run.workflow_id)
    if not workflow:
        yield {"type": "error", "message": f"工作流模板不存在: {run.workflow_id}"}
        return

    # 更新变量
    if variable_updates:
        run.variable_values.update(variable_updates)
        _run_store.update_run(run)

    if decision == "skip":
        # 标记当前步骤为跳过
        i = run.current_step
        if i < len(run.steps_status):
            run.steps_status[i]["status"] = "skipped"
        run.current_step = i + 1
        _run_store.update_run(run)
        # 继续执行下一步
        async for event in execute_workflow(
            workflow, run.variable_values, run_id=run_id,
            start_from_step=run.current_step,
        ):
            yield event
        return

    if decision == "retry":
        # 从当前步骤重试
        async for event in execute_workflow(
            workflow, run.variable_values, run_id=run_id,
            start_from_step=run.current_step,
        ):
            yield event
        return


def get_engine():
    """获取执行引擎单例（无状态，不需要单例，但保持接口一致）"""
    return execute_workflow, continue_workflow, _run_store
