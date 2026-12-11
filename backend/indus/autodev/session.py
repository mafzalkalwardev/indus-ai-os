"""Persistent autonomous development sessions (C005)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any


@dataclass
class DevSession:
    session_id: str
    objective: str
    status: str  # active|paused|completed|failed|cancelled
    workspace: str | None = None
    commit: str | None = None
    retries: int = 0
    requirements: list[str] = field(default_factory=list)
    plan: dict[str, Any] | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    live_model: bool = False
    updated_at: str = ""

    def add_event(self, name: str, **payload: Any) -> None:
        self.events.append({"at": datetime.now(UTC).isoformat(), "name": name, **payload})
        self.updated_at = self.events[-1]["at"]

    def to_dict(self) -> dict:
        return asdict(self)


class SessionStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.sessions: dict[str, DevSession] = {}
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            for item in data.get("sessions", []):
                session = DevSession(**item)
                self.sessions[session.session_id] = session

    def save(self) -> None:
        payload = {"sessions": [item.to_dict() for item in self.sessions.values()]}
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def create(self, session_id: str, objective: str, requirements: list[str] | None = None) -> DevSession:
        session = DevSession(
            session_id=session_id,
            objective=objective,
            status="active",
            requirements=list(requirements or []),
            updated_at=datetime.now(UTC).isoformat(),
        )
        session.add_event("created")
        self.sessions[session_id] = session
        self.save()
        return session

    def get(self, session_id: str) -> DevSession:
        return self.sessions[session_id]

    def pause(self, session_id: str) -> DevSession:
        session = self.sessions[session_id]
        session.status = "paused"
        session.add_event("paused")
        self.save()
        return session

    def resume(self, session_id: str) -> DevSession:
        session = self.sessions[session_id]
        if session.status not in {"paused", "active", "failed"}:
            raise ValueError(f"Cannot resume session in status {session.status}")
        session.status = "active"
        session.add_event("resumed")
        self.save()
        return session

    def complete(self, session_id: str, *, success: bool, workspace: str | None = None, commit: str | None = None) -> DevSession:
        session = self.sessions[session_id]
        session.status = "completed" if success else "failed"
        session.workspace = workspace or session.workspace
        session.commit = commit or session.commit
        session.add_event("finished", success=success)
        self.save()
        return session
