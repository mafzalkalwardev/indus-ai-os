"""Interrupted-session recovery for independent engineering runs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any


@dataclass
class RecoveryCheckpoint:
    session_id: str
    objective: str
    phase: str
    workspace: str | None = None
    status: str = "running"  # running|interrupted|completed|failed|recovered
    details: dict[str, Any] = field(default_factory=dict)
    updated_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class RecoveryStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.checkpoints: dict[str, RecoveryCheckpoint] = {}
        if self.path.exists():
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            for item in payload.get("checkpoints", []):
                checkpoint = RecoveryCheckpoint(**item)
                self.checkpoints[checkpoint.session_id] = checkpoint

    def save(self) -> None:
        self.path.write_text(
            json.dumps({"checkpoints": [item.to_dict() for item in self.checkpoints.values()]}, indent=2),
            encoding="utf-8",
        )

    def mark(self, session_id: str, objective: str, phase: str, *, workspace: str | None = None, **details: Any) -> RecoveryCheckpoint:
        checkpoint = self.checkpoints.get(session_id) or RecoveryCheckpoint(session_id, objective, phase)
        checkpoint.objective = objective
        checkpoint.phase = phase
        checkpoint.workspace = workspace or checkpoint.workspace
        checkpoint.status = "running"
        checkpoint.details.update(details)
        checkpoint.updated_at = datetime.now(UTC).isoformat()
        self.checkpoints[session_id] = checkpoint
        self.save()
        return checkpoint

    def interrupt_all_running(self, reason: str = "unexpected_shutdown") -> list[str]:
        interrupted = []
        for checkpoint in self.checkpoints.values():
            if checkpoint.status == "running":
                checkpoint.status = "interrupted"
                checkpoint.details["interrupt_reason"] = reason
                checkpoint.updated_at = datetime.now(UTC).isoformat()
                interrupted.append(checkpoint.session_id)
        if interrupted:
            self.save()
        return interrupted

    def complete(self, session_id: str, *, success: bool) -> RecoveryCheckpoint:
        checkpoint = self.checkpoints[session_id]
        checkpoint.status = "completed" if success else "failed"
        checkpoint.updated_at = datetime.now(UTC).isoformat()
        self.save()
        return checkpoint


def recover_interrupted_session(store: RecoveryStore, session_id: str) -> RecoveryCheckpoint:
    checkpoint = store.checkpoints[session_id]
    if checkpoint.status != "interrupted":
        raise ValueError(f"Session {session_id} is not interrupted (status={checkpoint.status})")
    checkpoint.status = "recovered"
    checkpoint.phase = f"resume_from:{checkpoint.phase}"
    checkpoint.updated_at = datetime.now(UTC).isoformat()
    store.save()
    return checkpoint
