"""
工作流模板 + 执行实例 JSON 持久化（线程安全）
"""
import json
import os
import threading
from pathlib import Path
from typing import Optional

from backend.domains.workflows.models import Workflow, WorkflowRun

# 单例
_store: Optional["WorkflowStore"] = None
_store_lock = threading.Lock()


def get_workflow_store() -> "WorkflowStore":
    global _store
    with _store_lock:
        if _store is None:
            _store = WorkflowStore()
        return _store


class WorkflowStore:
    """线程安全的工作流模板 JSON 存储"""

    def __init__(self, file_path: str = "storage/workflows.json"):
        self._file_path = Path(file_path)
        self._lock = threading.Lock()
        self._workflows: dict[str, Workflow] = {}
        self._ensure_dir()
        self._load()

    def _ensure_dir(self):
        self._file_path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self):
        if not self._file_path.exists():
            return
        try:
            with open(self._file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            return
        workflows_raw = data.get("workflows", {})
        self._workflows = {}
        for wid, wdata in workflows_raw.items():
            self._workflows[wid] = Workflow.from_dict(wdata)

    def _save(self):
        payload = {"workflows": {wid: w.to_dict() for wid, w in self._workflows.items()}}
        tmp = self._file_path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self._file_path)

    def create(self, workflow: Workflow) -> Workflow:
        with self._lock:
            self._workflows[workflow.id] = workflow
            self._save()
        return workflow

    def get(self, workflow_id: str) -> Optional[Workflow]:
        with self._lock:
            return self._workflows.get(workflow_id)

    def get_by_name(self, name: str) -> Optional[Workflow]:
        with self._lock:
            for w in self._workflows.values():
                if w.name == name:
                    return w
        return None

    def list_all(self) -> list[Workflow]:
        with self._lock:
            return sorted(self._workflows.values(), key=lambda w: w.updated_at, reverse=True)

    def update(self, workflow_id: str, name: str = None, steps: list = None, purpose: str = None) -> Optional[Workflow]:
        import time
        with self._lock:
            w = self._workflows.get(workflow_id)
            if not w:
                return None
            if name is not None:
                w.name = name
            if purpose is not None:
                w.purpose = purpose
            if steps is not None:
                w.steps = steps
            w.updated_at = time.time()
            self._save()
            return w

    def delete(self, workflow_id: str) -> bool:
        with self._lock:
            if workflow_id not in self._workflows:
                return False
            del self._workflows[workflow_id]
            self._save()
            return True

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._workflows)


class RunStore:
    """工作流执行实例存储（每个 run 单独文件，支持断点续跑）"""

    def __init__(self, base_dir: str = "storage/runs"):
        self._base_dir = Path(base_dir)
        self._base_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _path(self, run_id: str) -> Path:
        return self._base_dir / f"{run_id}.json"

    def create_run(self, run: WorkflowRun) -> WorkflowRun:
        with self._lock:
            with open(self._path(run.run_id), "w", encoding="utf-8") as f:
                json.dump(run.to_dict(), f, ensure_ascii=False, indent=2)
        return run

    def get_run(self, run_id: str) -> Optional[WorkflowRun]:
        path = self._path(run_id)
        if not path.exists():
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                return WorkflowRun.from_dict(json.load(f))
        except (json.JSONDecodeError, OSError):
            return None

    def update_run(self, run: WorkflowRun) -> WorkflowRun:
        import time
        run.updated_at = time.time()
        return self.create_run(run)

    def delete_run(self, run_id: str) -> bool:
        path = self._path(run_id)
        if path.exists():
            path.unlink()
            return True
        return False

    def list_runs(self, limit: int = 20) -> list[WorkflowRun]:
        runs = []
        for path in sorted(self._base_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    runs.append(WorkflowRun.from_dict(json.load(f)))
            except Exception:
                continue
            if len(runs) >= limit:
                break
        return runs
