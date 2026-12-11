"""Persistent sequential local workflows and schedules."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict
import json
import logging
import time
from uuid import uuid4

from indus.hardware import probe


LOGGER = logging.getLogger(__name__)
RECIPES = {
    "host-report": ("hardware", "report"),
    "memory-report": ("memory", "report"),
    "workspace-report": ("hardware", "memory", "report"),
}
ROLES = {"hardware": "Hardware analyst", "memory": "Memory librarian", "report": "Report analyst"}
TERMINAL = {"completed", "failed", "cancelled"}


class TaskConflict(ValueError):
    pass


class TaskQueue:
    def __init__(self, store, data_path, retries, *, project_filter: str | None = None):
        self.store = store
        self.data_path = data_path
        self.retries = min(retries, 5)
        self.project_filter = project_filter
        self.changed = asyncio.Event()
        self.goals = None
        self.registry = {
            "hardware": self.hardware,
            "memory": self.memory,
            "report": self.report,
        }

    def hardware(self, project, previous):
        profile = probe(self.data_path)
        return {key: value for key, value in asdict(profile).items() if key != "cpu_flags"}

    def memory(self, project, previous):
        rows = self.store.search(project, "")
        return {"recent_conversations": [
            {"title": row["title"], "created_at": row["created_at"]} for row in rows
        ]}

    def report(self, project, previous):
        return {step: result for step, result in previous.items()}

    @staticmethod
    def log(db, job, event, detail=""):
        db.execute("INSERT INTO job_events (job_id, event, detail) VALUES (?, ?, ?)", (job, event, detail))

    @staticmethod
    def get_row(db, project, job):
        row = db.execute("SELECT * FROM jobs WHERE project = ? AND id = ?", (project, job)).fetchone()
        if row is None:
            raise KeyError(job)
        return row

    def submit(self, project, recipe, key):
        with self.store.connect(write=True) as db:
            row = db.execute(
                "SELECT * FROM jobs WHERE project = ? AND request_key = ?", (project, key),
            ).fetchone()
            if row:
                if row["recipe"] != recipe:
                    raise TaskConflict("Request key already belongs to another workflow")
                return self.serialize(row)
            job = self.insert(db, project, recipe, key, "approval")
            return self.serialize(self.get_row(db, project, job))

    def insert(self, db, project, recipe, key, state, available_at=None):
        job = uuid4().hex
        db.execute(
            """INSERT INTO jobs (id, project, recipe, request_key, status, available_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (job, project, recipe, key, state, int(time.time()) if available_at is None else available_at),
        )
        self.log(db, job, "created", state)
        return job

    def transition(self, project, job, target):
        with self.store.connect(write=True) as db:
            row = self.get_row(db, project, job)
            status = row["status"]
            if status == target:
                return self.serialize(row)
            if (target == "queued" and status != "approval") or (target == "cancelled" and status in TERMINAL):
                raise TaskConflict("Task state no longer allows this action")
            db.execute("UPDATE jobs SET status = ? WHERE id = ?", (target, job))
            self.log(db, job, target)
            return self.serialize(self.get_row(db, project, job))

    @staticmethod
    def serialize(row):
        result = dict(row)
        result["results"] = json.loads(result["results"])
        return result

    def list(self, project):
        with self.store.connect() as db:
            rows = db.execute("SELECT * FROM jobs WHERE project = ? ORDER BY rowid DESC LIMIT 50", (project,))
            return [self.serialize(row) for row in rows]

    def get(self, project, job):
        with self.store.connect() as db:
            result = self.serialize(self.get_row(db, project, job))
            result["events"] = [dict(row) for row in db.execute(
                "SELECT event, detail, at FROM job_events WHERE job_id = ? ORDER BY id", (job,),
            )]
            return result

    def schedule(self, project, recipe, interval, now):
        identifier = uuid4().hex
        with self.store.connect(write=True) as db:
            db.execute(
                "INSERT INTO schedules VALUES (?, ?, ?, ?, ?, 1)",
                (identifier, project, recipe, interval, now + interval),
            )
            return dict(db.execute("SELECT * FROM schedules WHERE id = ?", (identifier,)).fetchone())

    def schedules(self, project):
        with self.store.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM schedules WHERE project = ? ORDER BY next_at, id LIMIT 50", (project,),
            )]

    def disable_schedule(self, project, identifier):
        with self.store.connect(write=True) as db:
            if not db.execute("UPDATE schedules SET enabled = 0 WHERE project = ? AND id = ?",
                              (project, identifier)).rowcount:
                raise KeyError(identifier)

    def recover(self):
        with self.store.connect(write=True) as db:
            jobs = db.execute(
                """SELECT id, retries FROM jobs WHERE status = 'running'
                   AND (:allowed IS NULL OR project IN (SELECT value FROM json_each(:allowed)))""",
                {"allowed": self.project_filter},
            ).fetchall()
            for job in jobs:
                retries = job["retries"] + 1
                status = "queued" if retries <= self.retries else "failed"
                db.execute("UPDATE jobs SET status = ?, retries = ? WHERE id = ?",
                           (status, retries, job["id"]))
                self.log(db, job["id"], "recovered" if status == "queued" else "failed", "interrupted")

    def claim(self, now):
        with self.store.connect(write=True) as db:
            parameters = {"now": now, "allowed": self.project_filter}
            schedules = db.execute(
                """SELECT * FROM schedules WHERE enabled AND next_at <= :now
                   AND (:allowed IS NULL OR project IN (SELECT value FROM json_each(:allowed)))
                   ORDER BY next_at LIMIT 16""", parameters,
            ).fetchall()
            for schedule in schedules:
                key = f"schedule:{schedule['id']}:{schedule['next_at']}"
                self.insert(db, schedule["project"], schedule["recipe"], key, "queued", available_at=now)
                db.execute("UPDATE schedules SET next_at = ? WHERE id = ?",
                           (now + schedule["interval_seconds"], schedule["id"]))
            row = db.execute(
                """SELECT * FROM jobs WHERE status = 'queued' AND available_at <= :now
                   AND (:allowed IS NULL OR project IN (SELECT value FROM json_each(:allowed)))
                   ORDER BY available_at, rowid LIMIT 1""",
                parameters,
            ).fetchone()
            if row is None:
                return None
            db.execute("UPDATE jobs SET status = 'running' WHERE id = ?", (row["id"],))
            self.log(db, row["id"], "claimed")
            return self.serialize(row)

    def checkpoint(self, job, step, result, now, failure=None):
        identifier = job["id"]
        with self.store.connect(write=True) as db:
            row = self.get_row(db, job["project"], identifier)
            if row["status"] != "running" or row["step"] != job["step"]:
                return
            if failure is None:
                cursor = row["step"] + 1
                results = {**job["results"], step: result}
                status = "completed" if cursor == len(RECIPES[row["recipe"]]) else "queued"
                db.execute(
                    "UPDATE jobs SET status = ?, step = ?, retries = 0, results = ? WHERE id = ?",
                    (status, cursor, json.dumps(results), identifier),
                )
                self.log(db, identifier, "checkpoint", step)
                if status == "completed":
                    self.log(db, identifier, "completed")
                return
            retries = row["retries"] + 1
            if retries <= self.retries:
                db.execute(
                    "UPDATE jobs SET status = 'queued', retries = ?, available_at = ? WHERE id = ?",
                    (retries, now + 2 ** retries, identifier),
                )
                self.log(db, identifier, "retry", failure)
            else:
                db.execute("UPDATE jobs SET status = 'failed', retries = ? WHERE id = ?", (retries, identifier))
                self.log(db, identifier, "failed", failure)

    async def run_one(self):
        job = await asyncio.to_thread(self.claim, int(time.time()))
        if job is None:
            return False
        step = RECIPES[job["recipe"]][job["step"]]
        try:
            value = await asyncio.to_thread(self.registry[step], job["project"], job["results"])
        except Exception as error:
            await asyncio.to_thread(self.checkpoint, job, step, None, int(time.time()), type(error).__name__)
        else:
            await asyncio.to_thread(self.checkpoint, job, step, value, int(time.time()))
        return True

    async def worker(self, stopping):
        while not stopping.is_set():
            self.changed.clear()
            try:
                worked = False
                if self.goals is None or not self.goals.execution_busy:
                    worked = await self.run_one()
                if self.goals is not None and not stopping.is_set():
                    worked = (await self.goals.run_one()) or worked
            except Exception as error:
                LOGGER.error("task_worker_error", extra={"error_type": type(error).__name__})
                worked = False
            if not worked and not stopping.is_set():
                try:
                    await asyncio.wait_for(self.changed.wait(), 1.0)
                except TimeoutError:
                    pass

    @asynccontextmanager
    async def lifespan(self, app):
        await asyncio.to_thread(self.recover)
        if self.goals is not None:
            await asyncio.to_thread(self.goals.recover)
        stopping = asyncio.Event()
        worker = asyncio.create_task(self.worker(stopping))
        try:
            yield
        finally:
            stopping.set()
            self.changed.set()
            await worker
