"""Record and retrieve verified engineering experiences."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from typing import Any


SCHEMA = """
CREATE TABLE IF NOT EXISTS experiences (
  id TEXT PRIMARY KEY,
  objective TEXT NOT NULL,
  strategy TEXT NOT NULL,
  model_used TEXT,
  tools_used TEXT NOT NULL,
  errors TEXT NOT NULL,
  failed_approaches TEXT NOT NULL,
  successful_solution TEXT NOT NULL,
  verification_evidence TEXT NOT NULL,
  resource_consumption TEXT NOT NULL,
  completion_status TEXT NOT NULL,
  lessons TEXT NOT NULL,
  confidence REAL NOT NULL,
  provenance TEXT NOT NULL,
  verified BOOLEAN NOT NULL,
  invalid BOOLEAN NOT NULL DEFAULT 0,
  superseded_by TEXT,
  project_context TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""


@dataclass
class ExperienceRecord:
    id: str
    objective: str
    strategy: str
    model_used: str | None
    tools_used: list[str]
    errors: list[str]
    failed_approaches: list[str]
    successful_solution: str
    verification_evidence: dict[str, Any]
    resource_consumption: dict[str, Any]
    completion_status: str
    lessons: list[str]
    confidence: float
    provenance: str
    verified: bool
    invalid: bool
    superseded_by: str | None
    project_context: str
    created_at: str

    def to_dict(self) -> dict:
        return asdict(self)


def _tokenize(text: str) -> set[str]:
    return {token.casefold() for token in re.findall(r"[A-Za-z0-9_]{3,}", text)}


class ExperienceStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as db:
            db.executescript(SCHEMA)

    def record(
        self,
        *,
        objective: str,
        strategy: str,
        successful_solution: str,
        verification_evidence: dict,
        completion_status: str,
        lessons: list[str],
        project_context: str = "",
        model_used: str | None = None,
        tools_used: list[str] | None = None,
        errors: list[str] | None = None,
        failed_approaches: list[str] | None = None,
        resource_consumption: dict | None = None,
        confidence: float = 0.5,
        provenance: str = "fixture",
        verified: bool = False,
    ) -> ExperienceRecord:
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("confidence must be in [0,1]")
        # Unverified model conclusions cannot be stored as verified facts.
        if verified and provenance.startswith("model-unverified"):
            raise ValueError("Unverified model conclusions cannot be marked verified")
        now = datetime.now(UTC).isoformat()
        payload = f"{objective}|{successful_solution}|{now}"
        identifier = hashlib.sha256(payload.encode()).hexdigest()[:32]
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                "INSERT INTO experiences VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    identifier,
                    objective,
                    strategy,
                    model_used,
                    json.dumps(tools_used or []),
                    json.dumps(errors or []),
                    json.dumps(failed_approaches or []),
                    successful_solution,
                    json.dumps(verification_evidence),
                    json.dumps(resource_consumption or {}),
                    completion_status,
                    json.dumps(lessons),
                    confidence,
                    provenance,
                    1 if verified else 0,
                    0,
                    None,
                    project_context,
                    now,
                ),
            )
        return self.get(identifier)

    def get(self, identifier: str) -> ExperienceRecord:
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM experiences WHERE id=?", (identifier,)).fetchone()
            if row is None:
                raise KeyError(identifier)
            return self._row(row)

    def invalidate(self, identifier: str, superseded_by: str | None = None) -> None:
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                "UPDATE experiences SET invalid=1, superseded_by=? WHERE id=?",
                (superseded_by, identifier),
            )

    def retrieve(self, query: str, *, verified_only: bool = True, limit: int = 5) -> list[tuple[float, ExperienceRecord]]:
        tokens = _tokenize(query)
        scored: list[tuple[float, ExperienceRecord]] = []
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("SELECT * FROM experiences WHERE invalid=0").fetchall()
        for row in rows:
            record = self._row(row)
            if verified_only and not record.verified:
                continue
            hay = _tokenize(
                record.objective + " " + record.strategy + " " + record.successful_solution + " "
                + " ".join(record.lessons) + " " + record.project_context
            )
            overlap = tokens & hay
            if overlap:
                score = float(len(overlap)) + (0.5 if record.verified else 0.0) + record.confidence
                scored.append((score, record))
        scored.sort(key=lambda item: (-item[0], item[1].created_at))
        return scored[:limit]

    @staticmethod
    def _row(row: sqlite3.Row) -> ExperienceRecord:
        return ExperienceRecord(
            id=row["id"],
            objective=row["objective"],
            strategy=row["strategy"],
            model_used=row["model_used"],
            tools_used=json.loads(row["tools_used"]),
            errors=json.loads(row["errors"]),
            failed_approaches=json.loads(row["failed_approaches"]),
            successful_solution=row["successful_solution"],
            verification_evidence=json.loads(row["verification_evidence"]),
            resource_consumption=json.loads(row["resource_consumption"]),
            completion_status=row["completion_status"],
            lessons=json.loads(row["lessons"]),
            confidence=row["confidence"],
            provenance=row["provenance"],
            verified=bool(row["verified"]),
            invalid=bool(row["invalid"]),
            superseded_by=row["superseded_by"],
            project_context=row["project_context"],
            created_at=row["created_at"],
        )
