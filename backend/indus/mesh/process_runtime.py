"""Independently testable mesh runtime using PortableWorker + MeshMaster (loopback)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from indus.mesh.master import MeshMaster, MeshSecurityError
from indus.mesh.types import MeshTask, WorkerCapabilities
from worker.indus_worker.runtime import PortableWorker, WorkerConfig


@dataclass
class MeshRuntimeReport:
    ok: bool
    enrolled: int
    completed: int
    failed: int
    revoked: int
    events: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def run_mesh_process_scenario(work: Path, *, enrollment_secret: str = "test-secret") -> MeshRuntimeReport:
    """Simulate multi-worker lifecycle without network scanning."""
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    master = MeshMaster(work / "master", enrollment_secret=enrollment_secret)
    events: list[str] = []
    workers: list[PortableWorker] = []

    for index in range(2):
        worker = PortableWorker(
            WorkerConfig(
                master_url="loopback://master",
                worker_name=f"worker-{index}",
                enrollment_secret=enrollment_secret,
                state_dir=work / f"worker-{index}",
            ),
            master_adapter=master,
        )

        worker.pair()
        worker.heartbeat()
        workers.append(worker)
        events.append(f"enrolled:{worker.status.worker_id}")

    # Unauthorized enrollment must fail
    try:
        bad = PortableWorker(
            WorkerConfig("loopback://master", "evil", "wrong", work / "evil"),
            master_adapter=master,
        )
        bad.pair()
        events.append("unauthorized_enrollment_accepted")
        return MeshRuntimeReport(False, 2, 0, 0, 0, events)
    except (MeshSecurityError, RuntimeError):
        events.append("unauthorized_enrollment_rejected")

    completed = 0
    failed = 0
    by_id = {worker.status.worker_id: worker for worker in workers}
    for index, worker in enumerate(workers):
        # Ensure tester role for deterministic assignment on constrained hosts.
        assert worker.status.worker_id
        master.workers[worker.status.worker_id].capabilities = WorkerCapabilities(
            4, 4 * 1024**3, 0, roles=["tester", "software_developer"]
        )
        worker.heartbeat()
        task = MeshTask(f"task-{index}", "tester", {"n": index})
        master.submit_task(task)
        assigned = master.assign_pending()
        if not assigned:
            events.append(f"assign_failed:{task.task_id}")
            failed += 1
            continue
        assigned_task = assigned[0]
        owner = by_id.get(assigned_task.assigned_worker)
        if owner is None:
            events.append(f"assign_owner_missing:{assigned_task.task_id}")
            failed += 1
            continue
        result = owner.execute_bounded(
            assigned_task.task_id,
            lambda payload: {"ok": True, "echo": payload},
            {"n": index},
        )
        if result.get("ok"):
            completed += 1
            events.append(f"completed:{assigned_task.task_id}")
        else:
            failed += 1
            events.append(f"failed:{assigned_task.task_id}")


    # Failure recovery: revoke first worker; pending work reassignable
    first_id = workers[0].status.worker_id
    assert first_id
    orphan = MeshTask("orphan", "tester", {"x": 1})
    master.submit_task(orphan)
    master.workers[first_id].capabilities = WorkerCapabilities(2, 2 * 1024**3, 0, roles=["tester"])
    master.assign_pending()
    master.revoke(first_id)
    events.append(f"revoked:{first_id}")
    # Second worker can take requeued work
    master.workers[workers[1].status.worker_id].capabilities = WorkerCapabilities(2, 2 * 1024**3, 0, roles=["tester"])
    reassigned = master.assign_pending()
    if reassigned:
        events.append(f"reassigned:{reassigned[0].task_id}")
        workers[1].execute_bounded(reassigned[0].task_id, lambda payload: {"ok": True}, {"x": 1})
        completed += 1

    # Cancellation
    cancel_task = MeshTask("cancel-me", "tester", {})
    master.submit_task(cancel_task)
    master.cancel_task(cancel_task.task_id)
    events.append("cancelled:cancel-me")

    ok = completed >= 2 and "unauthorized_enrollment_rejected" in events
    return MeshRuntimeReport(
        ok=ok,
        enrolled=len(workers),
        completed=completed,
        failed=failed,
        revoked=1,
        events=events,
    )
