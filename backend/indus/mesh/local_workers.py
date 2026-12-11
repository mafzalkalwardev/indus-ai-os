"""C011: multiple isolated local worker processes over loopback simulation."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class ProcessWorkerResult:
    worker_index: int
    task_id: str
    ok: bool
    detail: dict[str, Any]

    def to_dict(self) -> dict:
        return asdict(self)


def _process_task(payload: dict[str, Any]) -> dict[str, Any]:
    # Pure function for process pool: no shared sockets; simulates isolated worker.
    task_id = payload["task_id"]
    role = payload.get("role", "tester")
    if payload.get("fail"):
        return {"task_id": task_id, "ok": False, "error": "forced_failure", "role": role}
    return {
        "task_id": task_id,
        "ok": True,
        "role": role,
        "handled": sorted(payload.get("data", {}).keys()),
        "worker_index": payload.get("worker_index"),
    }


def run_local_process_pool(tasks: list[dict[str, Any]], *, max_workers: int = 4) -> list[ProcessWorkerResult]:
    results: list[ProcessWorkerResult] = []
    with ProcessPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_process_task, {**task, "worker_index": index % max_workers}): index
            for index, task in enumerate(tasks)
        }
        for future in as_completed(futures):
            index = futures[future]
            payload = future.result()
            results.append(
                ProcessWorkerResult(
                    worker_index=payload.get("worker_index", index),
                    task_id=payload["task_id"],
                    ok=bool(payload.get("ok")),
                    detail=payload,
                )
            )
    results.sort(key=lambda item: item.task_id)
    return results
