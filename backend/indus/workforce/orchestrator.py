"""Dependency-aware role graph with sequential/parallel execution modes."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import time
from typing import Any, Callable


@dataclass(frozen=True)
class AgentRole:
    name: str
    capabilities: tuple[str, ...]
    max_tokens_budget: int = 2048


DEFAULT_ROLES: tuple[AgentRole, ...] = (
    AgentRole("architect", ("plan", "review")),
    AgentRole("project_manager", ("plan", "delegate")),
    AgentRole("software_developer", ("code", "patch")),
    AgentRole("researcher", ("research", "summarize")),
    AgentRole("tester", ("test", "verify")),
    AgentRole("debugger", ("diagnose", "repair")),
    AgentRole("security_reviewer", ("review", "security")),
    AgentRole("documentation_writer", ("docs",)),
    AgentRole("release_engineer", ("package", "verify")),
    AgentRole("knowledge_manager", ("memory", "retrieve")),
    AgentRole("operations_assistant", ("ops", "monitor")),
    AgentRole("business_workflow_assistant", ("workflow", "draft")),
)


@dataclass
class WorkItem:
    id: str
    role: str
    action: str
    depends_on: list[str] = field(default_factory=list)
    payload: dict[str, Any] = field(default_factory=dict)
    status: str = "pending"
    result: dict[str, Any] | None = None
    attempts: int = 0


@dataclass
class WorkforceResult:
    success: bool
    items: list[dict[str, Any]]
    mode: str
    elapsed_ms: float
    notes: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


Handler = Callable[[WorkItem], dict[str, Any]]


class WorkforceOrchestrator:
    def __init__(self, roles: tuple[AgentRole, ...] = DEFAULT_ROLES, *, max_retries: int = 2):
        self.roles = {role.name: role for role in roles}
        self.max_retries = max_retries
        self.handlers: dict[str, Handler] = {}

    def register(self, action: str, handler: Handler) -> None:
        self.handlers[action] = handler

    def _ready(self, items: dict[str, WorkItem]) -> list[WorkItem]:
        ready = []
        for item in items.values():
            if item.status != "pending":
                continue
            if all(items[dep].status == "succeeded" for dep in item.depends_on):
                ready.append(item)
        return ready

    def run(self, graph: list[WorkItem], *, parallel: bool = False, cancel_check: Callable[[], bool] | None = None) -> WorkforceResult:
        started = time.perf_counter()
        items = {item.id: item for item in graph}
        notes: list[str] = []
        # Detect simple cycles / missing deps.
        for item in graph:
            for dep in item.depends_on:
                if dep not in items:
                    item.status = "failed"
                    item.result = {"error": f"missing dependency {dep}"}
            if item.role not in self.roles:
                item.status = "failed"
                item.result = {"error": f"unknown role {item.role}"}

        mode = "parallel" if parallel else "sequential"
        safety = 0
        while safety < 1000:
            safety += 1
            if cancel_check and cancel_check():
                notes.append("cancelled")
                break
            ready = self._ready(items)
            if not ready:
                if all(item.status in {"succeeded", "failed", "cancelled"} for item in items.values()):
                    break
                # Deadlock: pending items with unmet deps that will never succeed.
                for item in items.values():
                    if item.status == "pending":
                        item.status = "failed"
                        item.result = {"error": "deadlock_or_blocked_dependency"}
                notes.append("deadlock prevention triggered")
                break
            batch = ready if parallel else ready[:1]
            for item in batch:
                handler = self.handlers.get(item.action)
                if handler is None:
                    item.status = "failed"
                    item.result = {"error": f"no handler for {item.action}"}
                    continue
                while item.attempts <= self.max_retries and item.status not in {"succeeded", "cancelled"}:
                    item.attempts += 1
                    try:
                        item.result = handler(item)
                        item.status = "succeeded" if item.result.get("ok", True) else "failed"
                    except Exception as error:  # noqa: BLE001
                        item.result = {"ok": False, "error": str(error)}
                        item.status = "failed"
                    if item.status == "succeeded":
                        break
                    if item.attempts > self.max_retries:
                        break
                    item.status = "pending"
        success = all(item.status == "succeeded" for item in items.values())
        return WorkforceResult(
            success=success,
            items=[asdict(item) for item in items.values()],
            mode=mode,
            elapsed_ms=(time.perf_counter() - started) * 1000,
            notes=notes or [f"completed_at={datetime.now(UTC).isoformat()}"],
        )
