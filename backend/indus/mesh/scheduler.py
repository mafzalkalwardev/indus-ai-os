"""Resource-aware assignment of independent mesh tasks to enrolled workers."""

from __future__ import annotations

import time
from typing import Iterable

from indus.mesh.types import MeshTask, WorkerInfo

ROLE_PREFERENCE = {
    "planner": ("planner", "supervisor"),
    "software_developer": ("software_developer", "developer"),
    "researcher": ("researcher",),
    "tester": ("tester",),
    "debugger": ("debugger",),
    "security_reviewer": ("security_reviewer", "reviewer"),
    "documentation_agent": ("documentation_agent", "documentation"),
}


class MeshScheduler:
    def __init__(self):
        self.last_overhead_ms: float = 0.0

    def score_worker(self, task: MeshTask, worker: WorkerInfo) -> float:
        caps = worker.capabilities
        if task.required_ram_bytes and caps.ram_available_bytes < task.required_ram_bytes:
            return -1.0
        if task.required_vram_bytes and caps.vram_available_bytes < task.required_vram_bytes:
            return -1.0
        preferred = ROLE_PREFERENCE.get(task.role, (task.role,))
        role_hit = 2.0 if any(role in caps.roles for role in preferred) else 0.0
        load_penalty = worker.current_tasks * 1.5
        ram_score = min(caps.ram_available_bytes / max(task.required_ram_bytes or 1, 1), 8.0)
        vram_score = 0.0
        if task.required_vram_bytes:
            vram_score = min(caps.vram_available_bytes / max(task.required_vram_bytes, 1), 4.0)
        cpu_score = min(caps.cpu_logical / 4.0, 5.0)
        return role_hit + ram_score + vram_score + cpu_score - load_penalty

    def assign(self, tasks: Iterable[MeshTask], workers: list[WorkerInfo]) -> list[MeshTask]:
        started = time.perf_counter()
        assigned: list[MeshTask] = []
        # Greedy independent assignment (no model sharding).
        busy = {worker.worker_id: worker.current_tasks for worker in workers}
        originals = {worker.worker_id: worker.current_tasks for worker in workers}
        for task in tasks:
            best: WorkerInfo | None = None
            best_score = -1.0
            for worker in workers:
                worker.current_tasks = busy.get(worker.worker_id, 0)
                score = self.score_worker(task, worker)
                if score > best_score:
                    best_score = score
                    best = worker
            if best is None or best_score < 0:
                continue
            task.assigned_worker = best.worker_id
            busy[best.worker_id] = busy.get(best.worker_id, 0) + 1
            assigned.append(task)
        # Restore; master increments current_tasks on formal assignment.
        for worker in workers:
            worker.current_tasks = originals[worker.worker_id]
        self.last_overhead_ms = (time.perf_counter() - started) * 1000.0
        return assigned

    def simulate_pool(self, count: int, *, base_ram: int = 12 * 1024**3, base_vram: int = 6 * 1024**3) -> list[WorkerInfo]:
        from indus.mesh.types import WorkerCapabilities

        workers = []
        roles_cycle = [
            "planner", "software_developer", "researcher", "tester",
            "debugger", "security_reviewer", "documentation_agent",
        ]
        for index in range(count):
            caps = WorkerCapabilities(
                cpu_logical=28,
                ram_available_bytes=base_ram - (index % 3) * 512 * 1024**2,
                vram_available_bytes=base_vram if index % 2 == 0 else 0,
                gpus=["RTX 4060"] if index % 2 == 0 else [],
                loaded_models=["qwen-coder-fixture"] if index % 2 == 0 else [],
                roles=[roles_cycle[index % len(roles_cycle)], "software_developer"],
                os="simulated",
            )
            workers.append(
                WorkerInfo(
                    worker_id=f"sim-{index:02d}",
                    name=f"sim-worker-{index}",
                    token_hash="sim",
                    capabilities=caps,
                    last_heartbeat=time.monotonic(),
                    address=f"loopback://sim/{index}",
                )
            )
        return workers
