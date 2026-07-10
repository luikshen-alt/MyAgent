"""
工作流管理工具 — Agent 自然语言管理/执行工作流
"""
from tools.workflow_manager.tool import (
    WorkflowManagerTool,
    list_workflows, get_workflow, save_workflow,
    delete_workflow, run_workflow, continue_workflow,
    add_workflow_step, get_workflow_steps, clear_workflow_steps,
    update_workflow_step, append_workflow_step,
)

__all__ = [
    "WorkflowManagerTool",
    "list_workflows", "get_workflow", "save_workflow",
    "delete_workflow", "run_workflow", "continue_workflow",
    "add_workflow_step", "get_workflow_steps", "clear_workflow_steps",
]
