"""Project knowledge indexing and citation-oriented retrieval."""

import hashlib
import json
import math
import re
from typing import Protocol
from urllib.parse import urlsplit
from uuid import uuid4

MAX_DOCUMENT = 256 * 1024
MAX_EMBEDDING_DIMENSIONS = 1024


class KnowledgeError(ValueError):
    pass


class EmbeddingProvider(Protocol):
    identifier: str

    def embed(self, text: str) -> list[float]: ...


def source_uri(value: str | None):
    if value is None:
        return None
    try:
        url = urlsplit(value)
        if url.scheme in {"https", "http"} and url.hostname and not url.username and not url.password:
            return value
    except ValueError:
        pass
    raise KnowledgeError("Source provenance needs an HTTP or HTTPS URL")


class KnowledgeIndex:
    def __init__(self, store, embedding: EmbeddingProvider | None = None):
        self.store = store
        self.embedding = embedding

    def vector(self, text: str):
        if self.embedding is None:
            return None
        vector = self.embedding.embed(text)
        if not 1 <= len(vector) <= MAX_EMBEDDING_DIMENSIONS or not all(math.isfinite(v) for v in vector):
            raise KnowledgeError("Embedding provider returned an invalid vector")
        norm = math.hypot(*vector)
        if not norm:
            raise KnowledgeError("Embedding provider returned a zero vector")
        return [value / norm for value in vector]

    def add(self, project, title, text, uri=None, filename=None):
        size = len(text.encode("utf-8"))
        if not text.strip() or size > MAX_DOCUMENT:
            raise KnowledgeError("Document must contain up to 256 KiB of UTF-8 text")
        if not title.strip() or len(title) > 160:
            raise KnowledgeError("Document title is required and limited to 160 characters")
        uri = source_uri(uri)
        provenance = json.dumps([uri, filename], ensure_ascii=True)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        vector = self.vector(text)
        identifier = uuid4().hex
        with self.store.connect(write=True) as db:
            cursor = db.execute(
                """INSERT INTO knowledge (id, project, title, uri, filename, body, sha256, provenance,
                                           embedding_id, vector)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(project, sha256, title, provenance) DO NOTHING""",
                (identifier, project, title, uri, filename, text, digest, provenance,
                 self.embedding.identifier if vector is not None else None,
                 json.dumps(vector) if vector is not None else None),
            )
            if cursor.rowcount:
                db.execute("INSERT INTO knowledge_fts (rowid, title, body) VALUES (?, ?, ?)",
                           (cursor.lastrowid, title, text))
            row = db.execute(
                """SELECT id, title, uri, filename, sha256, created_at FROM knowledge
                   WHERE project = ? AND sha256 = ? AND title = ? AND provenance = ?""",
                (project, digest, title, provenance),
            ).fetchone()
            return dict(row)

    def list(self, project, offset):
        with self.store.connect() as db:
            return [dict(row) for row in db.execute(
                """SELECT id, title, uri, filename, sha256, created_at FROM knowledge
                   WHERE project = ? ORDER BY rowid DESC LIMIT 40 OFFSET ?""",
                (project, offset),
            )]

    def get(self, project, identifier):
        with self.store.connect() as db:
            row = db.execute(
                """SELECT id, title, uri, filename, body, sha256, created_at
                   FROM knowledge WHERE project = ? AND id = ?""",
                (project, identifier),
            ).fetchone()
            if row is None:
                raise KeyError(identifier)
            return dict(row)

    def remove(self, project, identifier):
        with self.store.connect(write=True) as db:
            row = db.execute("SELECT rowid FROM knowledge WHERE project = ? AND id = ?",
                             (project, identifier)).fetchone()
            if row is None:
                raise KeyError(identifier)
            db.execute("DELETE FROM knowledge_fts WHERE rowid = ?", (row[0],))
            db.execute("DELETE FROM knowledge WHERE rowid = ?", (row[0],))

    def search(self, project, query, limit):
        terms = re.findall(r"[^\W_]+", query, flags=re.UNICODE)[:12]
        if not terms:
            return []
        expression = " AND ".join(f'"{term}"' for term in terms)
        with self.store.connect() as db:
            rows = db.execute(
                """SELECT k.id, k.title, k.uri, k.filename, k.sha256, k.embedding_id, k.vector,
                          snippet(knowledge_fts, 1, '', '', ' … ', 32) AS excerpt
                   FROM knowledge_fts JOIN knowledge k ON k.rowid = knowledge_fts.rowid
                   WHERE knowledge_fts MATCH ? AND k.project = ?
                   ORDER BY rank, k.rowid LIMIT 40""",
                (expression, project),
            ).fetchall()
        if self.embedding is not None and rows:
            target = self.vector(query)

            def score(row):
                if row["embedding_id"] != self.embedding.identifier:
                    return -2
                vector = json.loads(row["vector"])
                if len(vector) != len(target):
                    return -2
                return sum(a * b for a, b in zip(vector, target))

            rows.sort(key=score, reverse=True)
        return [
            {key: row[key] for key in ("id", "title", "uri", "filename", "sha256", "excerpt")}
            for row in rows[:limit]
        ]
