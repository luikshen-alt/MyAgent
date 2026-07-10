"""
工作流模板 + 执行实例数据模型
"""
import uuid
import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class WorkflowStep:
    """工作流中的一个步骤"""
    id: str
    order: int                         # 排序序号
    type: str                          # command|search|email|capture|navigate|fill|click|wait|upload
    description: str = ""              # 人读描述
    selector: str = ""                 # CSS 选择器（网页操作用）
    value: str = ""                    # 参数值
    variable: bool = False             # 是否变量
    variable_name: str = ""            # 变量名
    default_value: str = ""            # 默认值
    ask_each_time: bool = False        # 每次询问
    require_confirm: bool = False      # 执行前确认
    output: bool = False               # 结果输出到对话（非变量，是给用户看的）
    retry_count: int = 3               # 重试次数
    timeout: int = 30                  # 超时秒数

    def to_dict(self) -> dict:
        return {
            "id": self.id, "order": self.order, "type": self.type,
            "description": self.description, "selector": self.selector,
            "value": self.value, "variable": self.variable,
            "variable_name": self.variable_name, "default_value": self.default_value,
            "ask_each_time": self.ask_each_time, "require_confirm": self.require_confirm,
            "output": self.output,
            "retry_count": self.retry_count, "timeout": self.timeout,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "WorkflowStep":
        return cls(
            id=data.get("id", str(uuid.uuid4())[:8]),
            order=data.get("order", 0),
            type=data.get("type", "command"),
            description=data.get("description", ""),
            selector=data.get("selector", ""),
            value=data.get("value", ""),
            variable=data.get("variable", False),
            variable_name=data.get("variable_name", ""),
            default_value=data.get("default_value", ""),
            ask_each_time=data.get("ask_each_time", False),
            require_confirm=data.get("require_confirm", False),
            output=data.get("output", False),
            retry_count=data.get("retry_count", 3),
            timeout=data.get("timeout", 30),
        )


@dataclass
class Workflow:
    """工作流模板（Skill）"""
    id: str
    name: str
    purpose: str = ""                # 这个工作流被创建的目的
    steps: list = field(default_factory=list)
    created_at: float = 0.0
    updated_at: float = 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "purpose": self.purpose,
            "steps": [s.to_dict() if isinstance(s, WorkflowStep) else s for s in self.steps],
            "created_at": self.created_at, "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Workflow":
        steps_raw = data.get("steps", [])
        steps = [WorkflowStep.from_dict(s) if isinstance(s, dict) else s for s in steps_raw]
        return cls(
            id=data.get("id", ""), name=data.get("name", ""),
            purpose=data.get("purpose", ""), steps=steps,
            created_at=data.get("created_at", 0.0),
            updated_at=data.get("updated_at", 0.0),
        )

    @classmethod
    def create(cls, name: str, purpose: str = "", steps: list = None) -> "Workflow":
        now = time.time()
        return cls(
            id=str(uuid.uuid4())[:8], name=name.strip(), purpose=purpose.strip(),
            steps=steps or [], created_at=now, updated_at=now,
        )

    @property
    def step_count(self) -> int:
        return len(self.steps)

    @property
    def variables(self) -> list[dict]:
        """提取所有变量"""
        vars_list = []
        for s in self.steps:
            step = s if isinstance(s, WorkflowStep) else WorkflowStep.from_dict(s)
            if step.variable:
                vars_list.append({
                    "step_id": step.id, "name": step.variable_name,
                    "default": step.default_value, "ask_each_time": step.ask_each_time,
                })
        return vars_list


@dataclass
class WorkflowRun:
    """工作流执行实例（断点续跑）"""
    run_id: str
    workflow_id: str
    workflow_name: str
    status: str = "running"              # running|paused|completed|failed|cancelled
    current_step: int = 0
    total_steps: int = 0
    steps_status: list = field(default_factory=list)  # [{step_id, status, error?}]
    variable_values: dict = field(default_factory=dict)
    created_at: float = 0.0
    updated_at: float = 0.0

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id, "workflow_id": self.workflow_id,
            "workflow_name": self.workflow_name, "status": self.status,
            "current_step": self.current_step, "total_steps": self.total_steps,
            "steps_status": self.steps_status, "variable_values": self.variable_values,
            "created_at": self.created_at, "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "WorkflowRun":
        return cls(
            run_id=data.get("run_id", ""), workflow_id=data.get("workflow_id", ""),
            workflow_name=data.get("workflow_name", ""), status=data.get("status", "running"),
            current_step=data.get("current_step", 0), total_steps=data.get("total_steps", 0),
            steps_status=data.get("steps_status", []),
            variable_values=data.get("variable_values", {}),
            created_at=data.get("created_at", 0.0), updated_at=data.get("updated_at", 0.0),
        )

    @classmethod
    def create(cls, workflow: Workflow, variable_values: dict = None) -> "WorkflowRun":
        now = time.time()
        steps = workflow.steps if isinstance(workflow.steps[0], WorkflowStep) \
            else [WorkflowStep.from_dict(s) for s in workflow.steps] if workflow.steps else []
        return cls(
            run_id=f"run_{int(now)}_{workflow.id}",
            workflow_id=workflow.id, workflow_name=workflow.name,
            total_steps=len(steps),
            steps_status=[{"step_id": s.id if isinstance(s, WorkflowStep) else s.get("id",""),
                           "order": s.order if isinstance(s, WorkflowStep) else s.get("order",0),
                           "status": "pending"} for s in steps],
            variable_values=variable_values or {},
            created_at=now, updated_at=now,
        )
