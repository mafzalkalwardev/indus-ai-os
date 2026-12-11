"""Versioned continuation package load, integrity check, and approval gate."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
from typing import Any


class ContinuationValidationError(ValueError):
    pass


REQUIRED_KEYS = frozenset({
    "package_id",
    "version",
    "grants_execution",
    "requires_owner_approval",
    "approved",
    "remaining_goals",
    "known_blockers",
    "approved_execution_scope",
})


@dataclass
class ContinuationPackage:
    path: Path
    data: dict[str, Any]
    sha256: str
    validated_at: str
    runnable_goal_ids: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def approved(self) -> bool:
        return bool(self.data.get("approved"))

    @property
    def grants_execution(self) -> bool:
        return bool(self.data.get("grants_execution"))

    def to_dict(self) -> dict:
        return asdict(self) | {"data": self.data}


def package_digest(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def load_continuation_package(
    path: Path,
    *,
    expected_sha256: str | None = None,
    owner_authorized: bool = False,
) -> ContinuationPackage:
    path = Path(path)
    if not path.exists():
        raise ContinuationValidationError(f"Continuation package missing: {path}")
    raw = path.read_text(encoding="utf-8")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    if expected_sha256 and digest.casefold() != expected_sha256.casefold():
        raise ContinuationValidationError("Continuation package integrity check failed")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ContinuationValidationError(f"Invalid JSON: {error}") from error
    if not isinstance(data, dict):
        raise ContinuationValidationError("Package root must be an object")
    missing = REQUIRED_KEYS - set(data)
    if missing:
        raise ContinuationValidationError(f"Missing required keys: {sorted(missing)}")
    if data.get("grants_execution") is True:
        raise ContinuationValidationError("Package must not set grants_execution=true")
    if not isinstance(data.get("remaining_goals"), list):
        raise ContinuationValidationError("remaining_goals must be a list")
    notes: list[str] = []
    if data.get("approved") and not owner_authorized:
        notes.append("Package marked approved in file but owner_authorized=False — treating as unapproved")
        data = {**data, "approved": False}
    runnable: list[str] = []
    if data.get("approved") and owner_authorized:
        for goal in data["remaining_goals"]:
            if isinstance(goal, dict) and goal.get("id"):
                runnable.append(str(goal["id"]))
    else:
        notes.append("Approval disabled — goals are reference-only until owner authorization")
    return ContinuationPackage(
        path=path.resolve(),
        data=data,
        sha256=digest,
        validated_at=datetime.now(UTC).isoformat(),
        runnable_goal_ids=runnable,
        notes=notes,
    )
