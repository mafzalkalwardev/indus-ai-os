"""Bounded, persistent goals over registered read-only capabilities."""

import asyncio
import json
import time
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from indus.agent_roles import DEFAULT_ROLE, EVIDENCE, HANDOFF, ROLES, Capability, RoleId, review, summarize

TERMINAL = {"COMPLETED", "FAILED", "CANCELLED"}
ID = r"^[a-z][a-z0-9_-]{0,31}$"
StepId = Annotated[str, Field(pattern=ID)]


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: StepId
    capability: Capability
    role: RoleId | None = None
    depends_on: list[StepId] = Field(default_factory=list, max_length=12)

    @property
    def assigned_role(self):
        return self.role or DEFAULT_ROLE[self.capability]

    @model_validator(mode="after")
    def validate_role(self):
        if self.capability not in ROLES[self.assigned_role].tools:
            raise ValueError("Role is not permitted to use this capability")
        if self.capability in HANDOFF and not self.depends_on:
            raise ValueError("Hand-off capability needs at least one declared dependency")
        return self


class GoalIntent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    objective: str = Field(min_length=1, max_length=1000)
    criteria: list[str] = Field(min_length=1, max_length=12)
    capabilities: list[Capability] = Field(min_length=1, max_length=4)
    priority: int = Field(default=0, ge=0, le=10)
    max_seconds: int = Field(default=120, ge=5, le=1200)
    max_retries: int = Field(default=1, ge=0, le=2)

    @model_validator(mode="after")
    def validate_intent(self):
        if not self.objective.strip() or any(not item.strip() or len(item) > 240 for item in self.criteria):
            raise ValueError("Provide an objective and bounded success criteria")
        return self


class GoalSpec(GoalIntent):
    steps: list[Step] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_plan(self):
        ids = {step.id for step in self.steps}
        if len(ids) != len(self.steps):
            raise ValueError("Step IDs must be unique")
        pending = {step.id: set(step.depends_on) for step in self.steps}
        if any(step.capability not in self.capabilities or not pending[step.id] <= ids for step in self.steps):
            raise ValueError("Plan contains an unauthorized capability or unknown dependency")
        while pending:
            resolved = {name for name, needs in pending.items() if not needs}
            if not resolved:
                raise ValueError("Plan dependencies contain a cycle")
            pending = {name: needs - resolved for name, needs in pending.items() if name not in resolved}
        return self


class GoalConflict(ValueError):
    pass


class GoalEngine:
    def __init__(self, store, registry, max_retries, *, project_filter: str | None = None):
        self.store = store
        self.registry = {"hardware": registry["hardware"], "memory": registry["memory"],
                         "summarize": summarize, "review": review}
        self.max_retries = max_retries
        self.project_filter = project_filter
        self.execution: asyncio.Task | None = None

    @property
    def execution_busy(self):
        return self.execution is not None and not self.execution.done()

    @staticmethod
    def observe_execution(task):
        if not task.cancelled():
            task.exception()

    @staticmethod
    def row(db, project, identifier):
        found = db.execute("SELECT * FROM goals WHERE project=? AND id=?", (project, identifier)).fetchone()
        if found is None:
            raise KeyError(identifier)
        return found

    @staticmethod
    def snapshot(row):
        return dict(row) | {"specification": json.loads(row["specification"]), "results": json.loads(row["results"])}

    @staticmethod
    def event(db, identifier, state, detail):
        db.execute("INSERT INTO goal_events (goal_id,state,detail,occurred_at) VALUES (?,?,?,?)",
                   (identifier, state, detail, time.time()))

    def state(self, db, identifier, state, detail):
        db.execute("UPDATE goals SET state=?, revision=revision+1 WHERE id=?", (state, identifier))
        self.event(db, identifier, state, detail)

    def submit(self, project, spec):
        identifier = uuid4().hex
        steps = [step.model_copy(update={"role": step.assigned_role}) for step in spec.steps]
        spec = spec.model_copy(update={"steps": steps})
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO goals (id,project,specification,state,priority) VALUES (?,?,?,?,?)",
                       (identifier, project, spec.model_dump_json(), "PENDING", spec.priority))
            for state, detail in (("PENDING", "submitted"), ("PLANNING", "validated")):
                self.event(db, identifier, state, detail)
            self.state(db, identifier, "WAITING_FOR_APPROVAL", "owner review required")
            return self.snapshot(self.row(db, project, identifier))

    def list(self, project):
        with self.store.connect() as db:
            rows = db.execute("SELECT * FROM goals WHERE project=? ORDER BY rowid DESC LIMIT 50", (project,))
            return [self.snapshot(row) for row in rows]

    def inspect(self, project, identifier):
        with self.store.connect() as db:
            result = self.snapshot(self.row(db, project, identifier))
            result["history"] = [dict(row) for row in db.execute(
                "SELECT state,detail,occurred_at FROM goal_events WHERE goal_id=? ORDER BY id", (identifier,)
            )]
            return result

    @staticmethod
    def require_pending_revision(row, revision):
        if row["revision"] != revision or row["state"] != "WAITING_FOR_APPROVAL":
            raise GoalConflict("Only the current unapproved plan can be edited")

    def reserve_replan(self, project, identifier, revision):
        with self.store.connect(write=True) as db:
            row = self.row(db, project, identifier)
            self.require_replan_revision(row, revision)
            attempts = db.execute(
                "SELECT COUNT(*) FROM goal_events WHERE goal_id=? AND detail='model replan requested'", (identifier,)
            ).fetchone()[0]
            if attempts >= 2:
                raise GoalConflict("This goal has reached its two model revision attempts")
            last = db.execute(
                "SELECT detail FROM goal_events WHERE goal_id=? AND detail!='model replan requested' ORDER BY id DESC LIMIT 1",
                (identifier,),
            ).fetchone()
            self.event(db, identifier, row["state"], "model replan requested")
            context = {"completed_steps": sorted(json.loads(row["results"]))}
            if row["state"] == "FAILED" and last is not None:
                context["failure"] = last["detail"]
            return GoalSpec.model_validate_json(row["specification"]), context

    @classmethod
    def require_replan_revision(cls, row, revision):
        if row["state"] == "FAILED" and row["revision"] == revision:
            if row["deadline"] is not None and time.time() < row["deadline"]:
                return
            raise GoalConflict("Recovery requires an execution failure with time remaining")
        cls.require_pending_revision(row, revision)

    def replace_steps(self, project, identifier, revision, steps, *, model_replan=False):
        with self.store.connect(write=True) as db:
            row = self.row(db, project, identifier)
            if model_replan:
                self.require_replan_revision(row, revision)
            else:
                self.require_pending_revision(row, revision)
            updated = json.loads(row["specification"])
            completed = json.loads(row["results"])
            old_steps = {step.id: step for step in GoalSpec.model_validate(updated).steps}
            new_steps = {step.id: step.model_copy(update={"role": step.assigned_role}) for step in steps}
            if any(new_steps.get(identifier) != old_steps[identifier].model_copy(
                update={"role": old_steps[identifier].assigned_role}
            ) for identifier in completed):
                raise GoalConflict("Completed steps and their dependencies must remain intact")
            if completed and len(steps) <= len(completed):
                raise GoalConflict("A recovery plan must include unfinished work")
            updated["steps"] = [step.model_dump() | {"role": step.assigned_role} for step in steps]
            spec = GoalSpec.model_validate(updated)
            db.execute("UPDATE goals SET specification=?, attempts=0 WHERE id=?", (spec.model_dump_json(), identifier))
            self.state(db, identifier, "WAITING_FOR_APPROVAL",
                       "model revised plan" if model_replan else "owner edited plan")
            return self.snapshot(self.row(db, project, identifier))

    def transition(self, project, identifier, action, revision):
        with self.store.connect(write=True) as db:
            row = self.row(db, project, identifier)
            current = row["state"]
            if row["revision"] != revision:
                raise GoalConflict("Goal changed; review the latest revision")
            if action == "cancel" and current not in TERMINAL:
                target = "CANCELLED"
            elif action == "pause" and current in {"PENDING", "RUNNING", "VERIFYING", "RETRYING"}:
                target = "PAUSED"
            elif action == "resume" and current == "PAUSED":
                completed_steps = len(json.loads(row["results"])) == len(json.loads(row["specification"])["steps"])
                target = "VERIFYING" if completed_steps else "PENDING"
            elif action in {"verify-pass", "verify-fail"} and current == "VERIFYING" and row["deadline"] is None:
                target = "COMPLETED" if action == "verify-pass" else "FAILED"
            elif action == "approve" and current == "WAITING_FOR_APPROVAL":
                target = "PENDING"
                if row["deadline"] is None:
                    db.execute("UPDATE goals SET deadline=? WHERE id=?",
                               (time.time() + json.loads(row["specification"])["max_seconds"], identifier))
                elif time.time() >= row["deadline"]:
                    raise GoalConflict("The original execution deadline has expired")
            else:
                raise GoalConflict("Action is invalid in this goal state")
            self.state(db, identifier, target, action)
            return self.snapshot(self.row(db, project, identifier))

    def emergency_stop(self):
        with self.store.connect(write=True) as db:
            for row in db.execute("SELECT id FROM goals WHERE state IN ('PENDING','RUNNING','VERIFYING','RETRYING')").fetchall():
                self.state(db, row["id"], "PAUSED", "emergency stop")

    def recover(self):
        with self.store.connect(write=True) as db:
            running = db.execute(
                """SELECT * FROM goals WHERE state='RUNNING'
                   AND (:allowed IS NULL OR project IN (SELECT value FROM json_each(:allowed)))""",
                {"allowed": self.project_filter},
            ).fetchall()
            for row in running:
                self.failure(db, row, GoalSpec.model_validate_json(row["specification"]), "interrupted")

    def failure(self, db, row, spec, reason):
        if row["attempts"] <= min(self.max_retries, spec.max_retries) and time.time() < row["deadline"]:
            self.state(db, row["id"], "RETRYING", reason)
        else:
            self.state(db, row["id"], "FAILED", reason)

    def claim(self):
        with self.store.connect(write=True) as db:
            row = db.execute(
                """SELECT * FROM goals WHERE deadline IS NOT NULL AND state IN ('PENDING','RETRYING')
                AND (:allowed IS NULL OR project IN (SELECT value FROM json_each(:allowed)))
                ORDER BY priority DESC,rowid LIMIT 1""",
                {"allowed": self.project_filter},
            ).fetchone()
            if row is None:
                return None
            if time.time() >= row["deadline"]:
                self.state(db, row["id"], "FAILED", "deadline exceeded")
                return None
            spec = GoalSpec.model_validate_json(row["specification"])
            if row["attempts"] > min(self.max_retries, spec.max_retries):
                self.state(db, row["id"], "FAILED", "retry limit reached")
                return None
            results = json.loads(row["results"])
            step = next((step for step in spec.steps
                         if step.id not in results and set(step.depends_on) <= results.keys()), None)
            if step is None:
                self.state(db, row["id"], "BLOCKED", "no executable dependency")
                return None
            db.execute("UPDATE goals SET attempts=attempts+1 WHERE id=?", (row["id"],))
            self.state(db, row["id"], "RUNNING", f"{step.id} delegated to {step.assigned_role}")
            return self.row(db, row["project"], row["id"]), spec, step, results

    def finish(self, claim, value, error):
        row, spec, step, results = claim
        with self.store.connect(write=True) as db:
            current = self.row(db, row["project"], row["id"])
            if current["state"] != "RUNNING" or current["revision"] != row["revision"]:
                return
            if time.time() >= row["deadline"]:
                self.state(db, row["id"], "FAILED", "deadline exceeded")
                return
            if error is None:
                self.state(db, row["id"], "VERIFYING", step.id)
                if not isinstance(value, dict) or EVIDENCE[step.capability] not in value:
                    error = "invalid evidence"
            if error is not None:
                self.failure(db, row, spec, f"{step.id}: {error}")
                return
            results[step.id] = value
            db.execute("UPDATE goals SET results=?,attempts=0 WHERE id=?", (json.dumps(results), row["id"]))
            complete = len(results) == len(spec.steps)
            self.state(db, row["id"], "VERIFYING" if complete else "PENDING",
                       "all evidence collected; owner criterion review required" if complete else "checkpoint " + step.id)
            if complete:
                db.execute("UPDATE goals SET deadline=NULL WHERE id=?", (row["id"],))

    async def run_one(self):
        if self.execution_busy:
            return False
        claim = await asyncio.to_thread(self.claim)
        if claim is None:
            return False
        row, _, step, results = claim
        inputs = {dependency: results[dependency] for dependency in step.depends_on}
        # Cancelling to_thread cannot stop the underlying callable. Keep its
        # task observable until it exits so the worker cannot overlap a retry.
        self.execution = asyncio.create_task(asyncio.to_thread(self.registry[step.capability], row["project"], inputs))
        self.execution.add_done_callback(self.observe_execution)
        try:
            result = await asyncio.wait_for(
                asyncio.shield(self.execution),
                timeout=min(ROLES[step.assigned_role].timeout_seconds, max(.01, row["deadline"] - time.time())),
            )
        except Exception as error:
            if isinstance(error, TimeoutError):
                reason = "step timed out"
            elif isinstance(error, OSError):
                reason = "local resource unavailable"
            else:
                reason = "step execution failed"
            await asyncio.to_thread(self.finish, claim, None, reason)
        else:
            await asyncio.to_thread(self.finish, claim, result, None)
        return True
