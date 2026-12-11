"""SQLite-backed permanent knowledge with versioning and lexical retrieval.

Embeddings are optional and unused by default (Host A friendly).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from typing import Any

from indus.permanent_knowledge.trust import ALL_TIERS


SCHEMA = """
CREATE TABLE IF NOT EXISTS knowledge (
  id TEXT PRIMARY KEY,
  trust_tier TEXT NOT NULL,
  category TEXT NOT NULL,
  title TEXT NOT NULL,
  path TEXT,
  media_type TEXT NOT NULL,
  content TEXT NOT NULL,
  content_sha256 TEXT NOT NULL,
  source TEXT NOT NULL,
  version INTEGER NOT NULL,
  superseded_by TEXT,
  invalid BOOLEAN NOT NULL DEFAULT 0,
  metadata TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_knowledge_tier ON knowledge(trust_tier);
CREATE INDEX IF NOT EXISTS idx_knowledge_sha ON knowledge(content_sha256);
CREATE INDEX IF NOT EXISTS idx_knowledge_category ON knowledge(category);
"""


@dataclass
class KnowledgeRecord:
    id: str
    trust_tier: str
    category: str
    title: str
    path: str | None
    media_type: str
    content: str
    content_sha256: str
    source: str
    version: int
    superseded_by: str | None
    invalid: bool
    metadata: dict[str, Any]
    created_at: str
    updated_at: str

    def to_dict(self) -> dict:
        return asdict(self)


def _tokenize(text: str) -> set[str]:
    return {token.casefold() for token in re.findall(r"[A-Za-z0-9_]{3,}", text)}


def _row(row: sqlite3.Row) -> KnowledgeRecord:
    return KnowledgeRecord(
        id=row["id"],
        trust_tier=row["trust_tier"],
        category=row["category"],
        title=row["title"],
        path=row["path"],
        media_type=row["media_type"],
        content=row["content"],
        content_sha256=row["content_sha256"],
        source=row["source"],
        version=row["version"],
        superseded_by=row["superseded_by"],
        invalid=bool(row["invalid"]),
        metadata=json.loads(row["metadata"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class KnowledgeStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def upsert(
        self,
        *,
        trust_tier: str,
        category: str,
        title: str,
        content: str,
        source: str,
        media_type: str = "text/markdown",
        path: str | None = None,
        metadata: dict | None = None,
        record_id: str | None = None,
    ) -> KnowledgeRecord:
        if trust_tier not in ALL_TIERS:
            raise ValueError(f"Unknown trust tier: {trust_tier}")
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        now = datetime.now(UTC).isoformat()
        with self._connect() as db:
            existing = db.execute(
                "SELECT * FROM knowledge WHERE content_sha256=? AND invalid=0 AND superseded_by IS NULL",
                (digest,),
            ).fetchone()
            if existing is not None:
                return _row(existing)
            identifier = record_id or hashlib.sha256(f"{trust_tier}:{title}:{digest}".encode()).hexdigest()[:32]
            prior = db.execute(
                "SELECT * FROM knowledge WHERE id=? ORDER BY version DESC LIMIT 1",
                (identifier,),
            ).fetchone()
            version = 1
            if prior is not None:
                # New version of same id: mark prior superseded by creating versioned row id.
                version = prior["version"] + 1
                new_id = f"{identifier}-v{version}"
                db.execute(
                    "UPDATE knowledge SET superseded_by=? WHERE id=?",
                    (new_id, prior["id"]),
                )
                identifier = new_id
            db.execute(
                "INSERT INTO knowledge VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    identifier,
                    trust_tier,
                    category,
                    title,
                    path,
                    media_type,
                    content,
                    digest,
                    source,
                    version,
                    None,
                    0,
                    json.dumps(metadata or {}, ensure_ascii=True),
                    now,
                    now,
                ),
            )
            row = db.execute("SELECT * FROM knowledge WHERE id=?", (identifier,)).fetchone()
            return _row(row)

    def invalidate(self, record_id: str, reason: str) -> None:
        with self._connect() as db:
            row = db.execute("SELECT metadata FROM knowledge WHERE id=?", (record_id,)).fetchone()
            if row is None:
                raise KeyError(record_id)
            meta = json.loads(row["metadata"])
            meta["invalidated_reason"] = reason
            db.execute(
                "UPDATE knowledge SET invalid=1, metadata=?, updated_at=? WHERE id=?",
                (json.dumps(meta), datetime.now(UTC).isoformat(), record_id),
            )

    def get(self, record_id: str) -> KnowledgeRecord:
        with self._connect() as db:
            row = db.execute("SELECT * FROM knowledge WHERE id=?", (record_id,)).fetchone()
            if row is None:
                raise KeyError(record_id)
            return _row(row)

    def list_active(self, trust_tier: str | None = None) -> list[KnowledgeRecord]:
        with self._connect() as db:
            if trust_tier:
                rows = db.execute(
                    "SELECT * FROM knowledge WHERE invalid=0 AND superseded_by IS NULL AND trust_tier=? ORDER BY updated_at DESC",
                    (trust_tier,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM knowledge WHERE invalid=0 AND superseded_by IS NULL ORDER BY updated_at DESC"
                ).fetchall()
            return [_row(row) for row in rows]

    def retrieve(self, query: str, *, limit: int = 8, trust_tiers: set[str] | None = None) -> list[tuple[float, KnowledgeRecord]]:
        tokens = _tokenize(query)
        scored: list[tuple[float, KnowledgeRecord]] = []
        for record in self.list_active():
            if trust_tiers is not None and record.trust_tier not in trust_tiers:
                continue
            hay = _tokenize(record.title + " " + record.category + " " + record.content[:8000])
            overlap = tokens & hay
            if not overlap:
                continue
            title_bonus = 1.0 if any(token in record.title.casefold() for token in tokens) else 0.0
            score = float(len(overlap)) + title_bonus
            if record.trust_tier == "trusted":
                score += 0.5
            scored.append((score, record))
        scored.sort(key=lambda item: (-item[0], item[1].title))
        return scored[:limit]

    def export_manifest(self) -> dict:
        records = self.list_active()
        return {
            "count": len(records),
            "records": [
                {
                    "id": item.id,
                    "trust_tier": item.trust_tier,
                    "category": item.category,
                    "title": item.title,
                    "content_sha256": item.content_sha256,
                    "version": item.version,
                    "source": item.source,
                }
                for item in records
            ],
        }
