"""Project-scoped SQLite conversation storage."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from uuid import uuid4


MIGRATIONS = (
    (
        """CREATE TABLE conversations (
            id TEXT PRIMARY KEY,
            project TEXT NOT NULL,
            title TEXT NOT NULL,
            model TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        )""",
        """CREATE TABLE messages (
            id INTEGER PRIMARY KEY,
            conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        )""",
        "CREATE INDEX conversations_project ON conversations(project, created_at)",
        "CREATE INDEX messages_conversation ON messages(conversation_id, id)",
    ),
    (
        """CREATE TABLE voice_history (
            id INTEGER PRIMARY KEY,
            operation TEXT NOT NULL CHECK (operation IN ('transcribe', 'synthesize')),
            language TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        )""",
    ),
    (
        """CREATE TABLE jobs (
            id TEXT PRIMARY KEY, project TEXT NOT NULL, recipe TEXT NOT NULL, request_key TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('approval','queued','running','completed','failed','cancelled')),
            available_at INTEGER NOT NULL, step INTEGER NOT NULL DEFAULT 0, retries INTEGER NOT NULL DEFAULT 0,
            results TEXT NOT NULL DEFAULT '{}', UNIQUE(project, request_key)
        )""",
        "CREATE INDEX jobs_ready ON jobs(status, available_at)",
        """CREATE TABLE job_events (
            id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            event TEXT NOT NULL, detail TEXT NOT NULL,
            at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        )""",
        "CREATE INDEX job_events_by_job ON job_events(job_id, id)",
        """CREATE TABLE schedules (
            id TEXT PRIMARY KEY, project TEXT NOT NULL, recipe TEXT NOT NULL,
            interval_seconds INTEGER NOT NULL CHECK (interval_seconds >= 60),
            next_at INTEGER NOT NULL, enabled INTEGER NOT NULL CHECK (enabled IN (0, 1))
        )""",
        "CREATE INDEX schedules_due ON schedules(enabled, next_at)",
    ),
    (
        """CREATE TABLE knowledge (
            id TEXT PRIMARY KEY, project TEXT NOT NULL, title TEXT NOT NULL, uri TEXT, filename TEXT,
            body TEXT NOT NULL, sha256 TEXT NOT NULL, provenance TEXT NOT NULL,
            embedding_id TEXT, vector TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
            UNIQUE(project, sha256, title, provenance)
        )""",
        "CREATE INDEX knowledge_project ON knowledge(project)",
        "CREATE VIRTUAL TABLE knowledge_fts USING fts5(title, body, tokenize = 'unicode61')",
        """CREATE TABLE projects (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT ''
        )""",
        "INSERT INTO projects (id, name) VALUES ('local', 'Local workspace')",
    ),
    (
        """CREATE TABLE integrations (
            id TEXT PRIMARY KEY, project TEXT NOT NULL, request_key TEXT NOT NULL, account TEXT NOT NULL,
            kind TEXT NOT NULL, payload TEXT NOT NULL, result TEXT,
            status TEXT NOT NULL CHECK (status IN (
                'proposal', 'approved', 'sending', 'completed', 'rejected', 'uncertain', 'cancelled'
            )),
            UNIQUE(project, request_key)
        )""",
        "CREATE INDEX integrations_project ON integrations(project)",
    ),
    (
        """CREATE TABLE goals (
            id TEXT PRIMARY KEY, project TEXT NOT NULL, specification TEXT NOT NULL,
            state TEXT NOT NULL CHECK (state IN ('PENDING','PLANNING','RUNNING','WAITING_FOR_APPROVAL',
                'VERIFYING','PAUSED','BLOCKED','RETRYING','COMPLETED','FAILED','CANCELLED')),
            results TEXT NOT NULL DEFAULT '{}', deadline REAL, priority INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0, revision INTEGER NOT NULL DEFAULT 0
        )""",
        "CREATE INDEX goals_ready ON goals(state, priority)",
        "CREATE INDEX goals_scope ON goals(project, id)",
        """CREATE TABLE goal_events (
            id INTEGER PRIMARY KEY, goal_id TEXT NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
            state TEXT NOT NULL, detail TEXT NOT NULL, occurred_at REAL NOT NULL
        )""",
        "CREATE INDEX goal_events_goal ON goal_events(goal_id, id)",
    ),
    (
        """CREATE TABLE developer_workspaces (
            id TEXT PRIMARY KEY, project TEXT NOT NULL, name TEXT NOT NULL, editable TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 0
        )""",
        "CREATE INDEX developer_workspace_scope ON developer_workspaces(project,id)",
        """CREATE TABLE developer_revisions (
            workspace TEXT NOT NULL REFERENCES developer_workspaces(id) ON DELETE CASCADE,
            revision INTEGER NOT NULL, files TEXT NOT NULL, detail TEXT NOT NULL,
            PRIMARY KEY(workspace,revision)
        )""",
        """CREATE TABLE developer_proposals (
            id TEXT PRIMARY KEY, workspace TEXT NOT NULL REFERENCES developer_workspaces(id) ON DELETE CASCADE,
            base INTEGER NOT NULL, edits TEXT NOT NULL, summary TEXT NOT NULL, applied INTEGER NOT NULL DEFAULT 0
        )""",
    ),
    (
        """CREATE TABLE context_notes (
            id TEXT PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL,
            goal_id TEXT REFERENCES goals(id) ON DELETE CASCADE,
            conversation_id TEXT REFERENCES conversations(id) ON DELETE CASCADE,
            body TEXT NOT NULL, fingerprint TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL,
            UNIQUE(project,fingerprint)
        )""",
        "CREATE INDEX context_notes_scope ON context_notes(project,goal_id,expires_at)",
    ),
)


class ConversationMissing(LookupError):
    pass


class MemoryStore:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect(write=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > len(MIGRATIONS):
                raise ValueError("Memory database schema is newer than this application")
            for index, migration in enumerate(MIGRATIONS[version:], version + 1):
                for statement in migration:
                    db.execute(statement)
                db.execute(f"PRAGMA user_version = {index}")

    @contextmanager
    def connect(self, *, write: bool = False):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        finally:
            db.close()

    @staticmethod
    def _conversation(db, project: str, conversation_id: str):
        row = db.execute(
            "SELECT * FROM conversations WHERE project = ? AND id = ?",
            (project, conversation_id),
        ).fetchone()
        if row is None:
            raise ConversationMissing
        return dict(row)

    def create(self, project: str, title: str, model: str | None):
        conversation_id = uuid4().hex
        with self.connect(write=True) as db:
            db.execute(
                "INSERT INTO conversations (id, project, title, model) VALUES (?, ?, ?, ?)",
                (conversation_id, project, title, model),
            )
            return self._conversation(db, project, conversation_id)

    def update(self, project: str, conversation_id: str, title: str, model: str | None):
        with self.connect(write=True) as db:
            self._conversation(db, project, conversation_id)
            db.execute(
                "UPDATE conversations SET title = ?, model = ? WHERE id = ?",
                (title, model, conversation_id),
            )
            return self._conversation(db, project, conversation_id)

    def delete(self, project: str, conversation_id: str):
        with self.connect(write=True) as db:
            self._conversation(db, project, conversation_id)
            db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))

    def search(self, project: str, query: str, offset: int = 0):
        with self.connect() as db:
            rows = db.execute(
                """SELECT c.* FROM conversations AS c WHERE c.project = ?
                AND (? = '' OR instr(lower(c.title), lower(?)) OR EXISTS (
                    SELECT 1 FROM messages AS m WHERE m.conversation_id = c.id
                    AND instr(lower(m.content), lower(?))
                )) ORDER BY c.created_at DESC, c.id DESC LIMIT 50 OFFSET ?""",
                (project, query, query, query, offset),
            )
            return [dict(row) for row in rows]

    def get(self, project: str, conversation_id: str, after: int = 0, limit: int = 100):
        with self.connect() as db:
            conversation = self._conversation(db, project, conversation_id)
            rows = db.execute(
                """SELECT id, role, content, created_at FROM messages
                WHERE conversation_id = ? AND id > ? ORDER BY id LIMIT ?""",
                (conversation_id, after, limit),
            )
            return {**conversation, "messages": [dict(row) for row in rows]}

    def recent(self, project: str, conversation_id: str):
        with self.connect() as db:
            conversation = self._conversation(db, project, conversation_id)
            rows = db.execute(
                """SELECT role, content FROM messages WHERE conversation_id = ?
                ORDER BY id DESC LIMIT 32""",
                (conversation_id,),
            )
            return conversation, [dict(row) for row in rows]

    def append(self, project: str, conversation_id: str, role: str, content: str):
        with self.connect(write=True) as db:
            self._conversation(db, project, conversation_id)
            db.execute(
                "INSERT INTO messages (conversation_id, role, content) VALUES (?, ?, ?)",
                (conversation_id, role, content),
            )

    def export(self, project: str, conversation_id: str):
        with self.connect() as db:
            yield self._conversation(db, project, conversation_id)
            rows = db.execute(
                """SELECT id, role, content, created_at FROM messages
                WHERE conversation_id = ? ORDER BY id""",
                (conversation_id,),
            )
            yield from map(dict, rows)

    def record_voice(self, operation: str, language: str, text: str):
        with self.connect(write=True) as db:
            db.execute(
                "INSERT INTO voice_history (operation, language, content) VALUES (?, ?, ?)",
                (operation, language, text),
            )

    def voice_history(self):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM voice_history ORDER BY id DESC LIMIT 50")
            return [dict(row) for row in rows]

    def clear_voice_history(self):
        with self.connect(write=True) as db:
            db.execute("DELETE FROM voice_history")
