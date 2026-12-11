"""Loopback simulated worker for mesh development (no network scanning)."""

from __future__ import annotations

import time
from typing import Any

from indus.mesh.master import MeshMaster
from indus.mesh.types import MeshTask, WorkerCapabilities


class SimulatedWorker:
    def __init__(self, master: MeshMaster, worker_id: str, token: str):
        self.master = master
        self.worker_id = worker_id
        self.token = token
        self.active: MeshTask | None = None
        self.visible_workloads: list[dict[str, Any]] = []

    def pulse(self, capabilities: WorkerCapabilities | None = None) -> None:
        self.master.heartbeat(
            self.worker_id,
            self.token,
            current_tasks=1 if self.active else 0,
            capabilities=capabilities,
        )

    def pull_and_run(self, task: MeshTask, *, fail: bool = False, sleep_s: float = 0.0) -> dict:
        self.master.start_task(self.worker_id, self.token, task.task_id)
        self.active = task
        self.visible_workloads.append({"task_id": task.task_id, "role": task.role, "state": "running"})
        if sleep_s:
            time.sleep(sleep_s)
        if fail:
            result = {"ok": False, "error": "simulated failure"}
            self.master.complete_task(self.worker_id, self.token, task.task_id, result, success=False)
            self.visible_workloads[-1]["state"] = "failed"
            self.active = None
            return result
        # Bounded synthetic work: echo role + payload keys only (no secrets).
        result = {
            "ok": True,
            "role": task.role,
            "handled_keys": sorted(task.payload.keys()),
            "worker_id": self.worker_id,
        }
        self.master.complete_task(self.worker_id, self.token, task.task_id, result, success=True)
        self.visible_workloads[-1]["state"] = "succeeded"
        self.active = None
        return result


def enroll_simulated(
    master: MeshMaster,
    name: str,
    capabilities: WorkerCapabilities,
    secret: str,
) -> SimulatedWorker:
    info, token = master.enroll_worker(name, capabilities, enrollment_secret=secret, expected_secret=secret)
    return SimulatedWorker(master, info.worker_id, token)
