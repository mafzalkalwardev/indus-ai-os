"""Shared mesh data types."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class WorkerCapabilities:
    cpu_logical: int
    ram_available_bytes: int
    vram_available_bytes: int
    gpus: list[str] = field(default_factory=list)
    loaded_models: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    os: str = "simulated"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class WorkerInfo:
    worker_id: str
    name: str
    token_hash: str
    capabilities: WorkerCapabilities
    enrolled: bool = True
    revoked: bool = False
    last_heartbeat: float = 0.0
    current_tasks: int = 0
    address: str = "loopback://simulated"

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["capabilities"] = self.capabilities.to_dict()
        return payload


@dataclass
class MeshTask:
    task_id: str
    role: str
    payload: dict[str, Any]
    required_ram_bytes: int = 0
    required_vram_bytes: int = 0
    timeout_seconds: float = 30.0
    permissions: list[str] = field(default_factory=list)
    status: str = "pending"  # pending|assigned|running|succeeded|failed|cancelled|timeout
    assigned_worker: str | None = None
    result: dict[str, Any] | None = None
    attempts: int = 0
    max_attempts: int = 3

    def to_dict(self) -> dict:
        return asdict(self)
