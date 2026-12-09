"""Owner-curated context records with offline ranking and explicit provenance."""

import hashlib
import json
import re
import time
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

IDENTIFIER = r"^[a-f0-9]{32}$"
SECRET = re.compile(
    r"(?i)(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|github_pat_[a-z\d_]{20,}|gh[pousr]_[a-z\d]{20,}|"
    r"bearer\s+\S{16,}|\b(?:password|api[_ -]?key|access[_ -]?token)\s*[:=]\s*\S+)"
)
WORDS = re.compile(r"[^\W_]+")
MAX_RECORDS = 256
MAX_CONTEXT_BYTES = 2048


def safe_reference(text: str) -> bool:
    return "<|" not in text and SECRET.search(text) is None


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["working", "project", "goal", "preference"]
    body: str = Field(min_length=1, max_length=4096)
    goal_id: str | None = Field(default=None, pattern=IDENTIFIER)
    conversation_id: str | None = Field(default=None, pattern=IDENTIFIER)
    ttl_seconds: int | None = Field(default=None, ge=60, le=31_536_000)

    @model_validator(mode="after")
    def validate_scope(self):
        if not self.body.strip() or len(self.body.encode("utf-8")) > 4096:
            raise ValueError("Context note must have between 1 and 4096 UTF-8 bytes")
        if not safe_reference(self.body):
            raise ValueError("Remove credentials or model control markers from the note")
        if (self.kind == "goal") != (self.goal_id is not None):
            raise ValueError("A goal ID belongs only on goal-specific notes")
        if self.kind == "preference" and self.conversation_id is not None:
            raise ValueError("Preferences require an explicit manual entry")
        if self.kind == "working" and self.ttl_seconds is not None and self.ttl_seconds > 86400:
            raise ValueError("Working notes expire within a day")
        return self


class ContextFull(ValueError):
    pass


class ContextMemory:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def check_scope(db, table, project, identifier):
        # Table names are fixed internal call sites.
        if identifier and db.execute(f"SELECT 1 FROM {table} WHERE project=? AND id=?",
                                     (project, identifier)).fetchone() is None:
            raise KeyError(identifier)

    def put(self, project, note):
        now = time.time()
        ttl = note.ttl_seconds if note.ttl_seconds is not None else (3600 if note.kind == "working" else None)
        body = note.body.strip()
        identity = json.dumps([note.kind, note.goal_id, note.conversation_id, body], ensure_ascii=False)
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        with self.store.connect(write=True) as db:
            self.check_scope(db, "goals", project, note.goal_id)
            self.check_scope(db, "conversations", project, note.conversation_id)
            db.execute("DELETE FROM context_notes WHERE project=? AND expires_at<=?", (project, now))
            existing = db.execute("SELECT * FROM context_notes WHERE project=? AND fingerprint=?",
                                  (project, digest)).fetchone()
            if existing:
                return self.public(existing)
            count = db.execute("SELECT count(*) FROM context_notes WHERE project=?", (project,)).fetchone()[0]
            if count >= MAX_RECORDS:
                raise ContextFull("Project context note limit reached")
            identifier = uuid4().hex
            db.execute("INSERT INTO context_notes VALUES (?,?,?,?,?,?,?,?,?)",
                       (identifier, project, note.kind, note.goal_id, note.conversation_id, body, digest,
                        now, now + ttl if ttl is not None else None))
            return self.public(db.execute("SELECT * FROM context_notes WHERE id=?", (identifier,)).fetchone())

    @staticmethod
    def public(row):
        return {key: row[key] for key in ("id", "kind", "goal_id", "conversation_id", "body", "created_at", "expires_at")}

    def search(self, project, query="", goal_id=None, limit=20):
        terms = set(WORDS.findall(query.casefold())[:32])
        with self.store.connect() as db:
            self.check_scope(db, "goals", project, goal_id)
            rows = db.execute(
                """SELECT * FROM context_notes WHERE project=? AND (goal_id IS NULL OR goal_id=?)
                AND (expires_at IS NULL OR expires_at>?) ORDER BY created_at DESC, id DESC""",
                (project, goal_id, time.time()),
            ).fetchall()
        ranked = [(len(terms.intersection(WORDS.findall(row["body"].casefold()))), row) for row in rows]
        if terms:
            ranked = sorted((item for item in ranked if item[0]), key=lambda item: -item[0])
        return [self.public(row) for _, row in ranked[:limit]]

    def remove(self, project, identifier):
        with self.store.connect(write=True) as db:
            count = db.execute("DELETE FROM context_notes WHERE project=? AND id=?", (project, identifier)).rowcount
            if not count:
                raise KeyError(identifier)

    def purge(self, project):
        with self.store.connect(write=True) as db:
            return db.execute("DELETE FROM context_notes WHERE project=? AND expires_at<=?",
                              (project, time.time())).rowcount

    def summary(self, project, conversation):
        _, recent = self.store.recent(project, conversation)
        extracts = []
        for item in reversed(recent[:8]):
            text = item["content"]
            excerpt = " ".join(text.split())[:180]
            if excerpt and safe_reference(text):
                extracts.append({"role": item["role"], "excerpt": excerpt})
        return {"mode": "extractive", "conversation_id": conversation, "excerpts": extracts}

    def context(self, project, query, *, goal_id=None):
        if not WORDS.search(query):
            return ""
        used = 0
        data = []
        for note in self.search(project, query, goal_id=goal_id, limit=8):
            if not safe_reference(note["body"]):
                continue
            excerpt = note["body"].encode("utf-8")[:480].decode("utf-8", errors="ignore")
            line = json.dumps({"note": note["id"], "kind": note["kind"], "text": excerpt}, ensure_ascii=False)
            line = line.replace("\u0085", r"\u0085").replace("\u2028", r"\u2028").replace("\u2029", r"\u2029")
            size = len(line.encode("utf-8")) + 1
            if used + size > MAX_CONTEXT_BYTES:
                break
            used += size
            data.append(line)
        return "\n".join(data)
