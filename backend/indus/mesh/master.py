"""Mesh master: enrollment, heartbeats, task lifecycle, audit, revocation."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import time
from typing import Any

from indus.mesh.scheduler import MeshScheduler
from indus.mesh.types import MeshTask, WorkerCapabilities, WorkerInfo


class MeshSecurityError(PermissionError):
    pass


class MeshMaster:
    def __init__(
        self,
        state_dir: Path,
        *,
        master_id: str | None = None,
        heartbeat_timeout: float = 15.0,
        enrollment_secret: str | None = None,
    ):
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.master_id = master_id or secrets.token_hex(8)
        self.heartbeat_timeout = heartbeat_timeout
        # Master-owned secret; workers present a candidate — they must not define expected_secret themselves.
        self.enrollment_secret = enrollment_secret or secrets.token_urlsafe(24)
        self.workers: dict[str, WorkerInfo] = {}
        self._tokens: dict[str, str] = {}  # worker_id -> plaintext token (in-memory only)
        self.tasks: dict[str, MeshTask] = {}
        self.audit: list[dict[str, Any]] = []
        self.scheduler = MeshScheduler()
        self._audit("master_started", master_id=self.master_id)


    def _audit(self, event: str, **payload: Any) -> None:
        self.audit.append({"at": datetime.now(UTC).isoformat(), "event": event, **payload})
        path = self.state_dir / "mesh-audit.jsonl"
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(self.audit[-1], ensure_ascii=True) + "\n")

    def enroll_worker(
        self,
        name: str,
        capabilities: WorkerCapabilities,
        *,
        enrollment_secret: str,
        expected_secret: str | None = None,
        address: str = "loopback://simulated",
    ) -> tuple[WorkerInfo, str]:
        expected = expected_secret if expected_secret is not None else self.enrollment_secret
        if not hmac.compare_digest(enrollment_secret, expected):
            self._audit("enrollment_rejected", name=name, reason="bad_secret")
            raise MeshSecurityError("Unauthorized worker enrollment")

        worker_id = secrets.token_hex(8)
        token = secrets.token_urlsafe(24)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        info = WorkerInfo(
            worker_id=worker_id,
            name=name,
            token_hash=token_hash,
            capabilities=capabilities,
            last_heartbeat=time.monotonic(),
            address=address,
        )
        self.workers[worker_id] = info
        self._tokens[worker_id] = token
        self._audit("worker_enrolled", worker_id=worker_id, name=name)
        return info, token

    def authenticate(self, worker_id: str, token: str) -> WorkerInfo:
        worker = self.workers.get(worker_id)
        if worker is None or worker.revoked or not worker.enrolled:
            raise MeshSecurityError("Unknown or revoked worker")
        if not hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(), worker.token_hash):
            self._audit("auth_failed", worker_id=worker_id)
            raise MeshSecurityError("Invalid worker token")
        return worker

    def heartbeat(self, worker_id: str, token: str, *, current_tasks: int | None = None,
                  capabilities: WorkerCapabilities | None = None) -> None:
        worker = self.authenticate(worker_id, token)
        worker.last_heartbeat = time.monotonic()
        if current_tasks is not None:
            worker.current_tasks = current_tasks
        if capabilities is not None:
            worker.capabilities = capabilities
        self._audit("heartbeat", worker_id=worker_id)

    def revoke(self, worker_id: str) -> None:
        worker = self.workers[worker_id]
        worker.revoked = True
        worker.enrolled = False
        self._tokens.pop(worker_id, None)
        for task in self.tasks.values():
            if task.assigned_worker == worker_id and task.status in {"assigned", "running"}:
                task.status = "pending"
                task.assigned_worker = None
        self._audit("worker_revoked", worker_id=worker_id)

    def submit_task(self, task: MeshTask) -> MeshTask:
        # Tasks never carry vault secrets by default policy.
        if "vault_secret" in task.payload or "credential" in task.payload:
            raise MeshSecurityError("Vault/credential payloads are forbidden on mesh tasks")
        self.tasks[task.task_id] = task
        self._audit("task_submitted", task_id=task.task_id, role=task.role)
        return task

    def available_workers(self) -> list[WorkerInfo]:
        now = time.monotonic()
        available = []
        for worker in self.workers.values():
            if worker.revoked or not worker.enrolled:
                continue
            if now - worker.last_heartbeat > self.heartbeat_timeout:
                self._audit("worker_stale", worker_id=worker.worker_id)
                continue
            available.append(worker)
        return available

    def assign_pending(self) -> list[MeshTask]:
        pending = [task for task in self.tasks.values() if task.status == "pending"]
        assigned = self.scheduler.assign(pending, self.available_workers())
        for task in assigned:
            task.status = "assigned"
            task.attempts += 1
            worker = self.workers[task.assigned_worker]  # type: ignore[index]
            worker.current_tasks += 1
            self._audit("task_assigned", task_id=task.task_id, worker_id=task.assigned_worker)
        return assigned

    def start_task(self, worker_id: str, token: str, task_id: str) -> MeshTask:
        self.authenticate(worker_id, token)
        task = self.tasks[task_id]
        if task.assigned_worker != worker_id or task.status != "assigned":
            raise MeshSecurityError("Task not assigned to this worker")
        task.status = "running"
        self._audit("task_started", task_id=task_id, worker_id=worker_id)
        return task

    def complete_task(self, worker_id: str, token: str, task_id: str, result: dict, *, success: bool) -> MeshTask:
        self.authenticate(worker_id, token)
        task = self.tasks[task_id]
        if task.assigned_worker != worker_id:
            raise MeshSecurityError("Task not assigned to this worker")
        task.result = result
        task.status = "succeeded" if success else "failed"
        worker = self.workers[worker_id]
        worker.current_tasks = max(0, worker.current_tasks - 1)
        self._audit("task_completed", task_id=task_id, success=success)
        if not success and task.attempts < task.max_attempts:
            task.status = "pending"
            task.assigned_worker = None
            self._audit("task_requeued", task_id=task_id, attempts=task.attempts)
        return task

    def cancel_task(self, task_id: str) -> MeshTask:
        task = self.tasks[task_id]
        task.status = "cancelled"
        if task.assigned_worker:
            worker = self.workers[task.assigned_worker]
            worker.current_tasks = max(0, worker.current_tasks - 1)
        self._audit("task_cancelled", task_id=task_id)
        return task

    def recover_disconnected(self) -> list[str]:
        """Requeue tasks from stale/disconnected workers."""
        now = time.monotonic()
        recovered = []
        for worker in self.workers.values():
            if worker.revoked:
                continue
            if now - worker.last_heartbeat <= self.heartbeat_timeout:
                continue
            for task in self.tasks.values():
                if task.assigned_worker == worker.worker_id and task.status in {"assigned", "running"}:
                    task.status = "pending"
                    task.assigned_worker = None
                    recovered.append(task.task_id)
                    self._audit("task_recovered_disconnect", task_id=task.task_id, worker_id=worker.worker_id)
            worker.current_tasks = 0
        return recovered

    def export_state(self) -> dict:
        return {
            "master_id": self.master_id,
            "workers": [item.to_dict() for item in self.workers.values()],
            "tasks": [item.to_dict() for item in self.tasks.values()],
            "audit_events": len(self.audit),
        }
