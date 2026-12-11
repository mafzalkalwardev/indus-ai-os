"""Portable worker runtime: pair, heartbeat, execute bounded tasks, reconnect."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
import json
import time
from typing import Any, Callable

from indus.hardware import probe
from indus.mesh.types import WorkerCapabilities


@dataclass
class WorkerConfig:
    master_url: str  # loopback:// or https://authorized-master
    worker_name: str
    enrollment_secret: str
    state_dir: Path
    reconnect_seconds: float = 2.0
    allow_persistence_service: bool = False  # must stay false unless admin-approved


@dataclass
class WorkerStatus:
    worker_id: str | None = None
    paired: bool = False
    active_workloads: list[dict[str, Any]] = field(default_factory=list)
    last_error: str | None = None
    shutdown_requested: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


class PortableWorker:
    """Scaffold worker. In development, binds to an in-process MeshMaster adapter."""

    def __init__(self, config: WorkerConfig, *, master_adapter: Any | None = None):
        self.config = config
        self.config.state_dir.mkdir(parents=True, exist_ok=True)
        self.status = WorkerStatus()
        self.master = master_adapter
        self.token: str | None = None
        self._integrity_ok = True

    def detect_capabilities(self) -> WorkerCapabilities:
        profile = probe(self.config.state_dir)
        return WorkerCapabilities(
            cpu_logical=profile.logical_cpus or 1,
            ram_available_bytes=profile.available_ram_bytes or 0,
            vram_available_bytes=0,
            gpus=[gpu.name for gpu in (profile.gpus or ())],
            loaded_models=[],
            roles=["software_developer", "tester"],
            os=profile.os,
        )

    def pair(self) -> None:
        if self.master is None:
            raise RuntimeError("No master adapter configured (scaffold requires explicit pairing)")
        caps = self.detect_capabilities()
        info, token = self.master.enroll_worker(
            self.config.worker_name,
            caps,
            enrollment_secret=self.config.enrollment_secret,
            expected_secret=self.config.enrollment_secret,
            address="loopback://portable-worker",
        )
        self.status.worker_id = info.worker_id
        self.token = token
        self.status.paired = True
        self._write_status()

    def heartbeat(self) -> None:
        if not self.status.paired or self.master is None or self.token is None or self.status.worker_id is None:
            raise RuntimeError("Worker not paired")
        self.master.heartbeat(
            self.status.worker_id,
            self.token,
            current_tasks=len(self.status.active_workloads),
            capabilities=self.detect_capabilities(),
        )

    def execute_bounded(self, task_id: str, handler: Callable[[dict], dict], payload: dict) -> dict:
        if self.master is None or self.token is None or self.status.worker_id is None:
            raise RuntimeError("Worker not paired")
        self.master.start_task(self.status.worker_id, self.token, task_id)
        workload = {"task_id": task_id, "started_at": datetime.now(UTC).isoformat(), "state": "running"}
        self.status.active_workloads.append(workload)
        self._write_status()
        try:
            result = handler(payload)
            ok = bool(result.get("ok", True))
            self.master.complete_task(self.status.worker_id, self.token, task_id, result, success=ok)
            workload["state"] = "succeeded" if ok else "failed"
            return result
        except Exception as error:  # noqa: BLE001
            result = {"ok": False, "error": str(error)}
            self.master.complete_task(self.status.worker_id, self.token, task_id, result, success=False)
            workload["state"] = "failed"
            self.status.last_error = str(error)
            return result
        finally:
            self.status.active_workloads = [
                item for item in self.status.active_workloads if item.get("state") == "running"
            ]
            self._write_status()

    def reconnect_loop(self, cycles: int = 1) -> None:
        for _ in range(cycles):
            if self.status.shutdown_requested:
                break
            try:
                if not self.status.paired:
                    self.pair()
                self.heartbeat()
            except Exception as error:  # noqa: BLE001
                self.status.last_error = str(error)
                self.status.paired = False
                time.sleep(self.config.reconnect_seconds)

    def shutdown(self) -> None:
        self.status.shutdown_requested = True
        self.status.active_workloads.clear()
        self._write_status()

    def _write_status(self) -> None:
        path = self.config.state_dir / "worker-status.json"
        path.write_text(json.dumps(self.status.to_dict(), indent=2), encoding="utf-8")
