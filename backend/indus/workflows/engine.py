"""Authorized business workflow scaffolding with synthetic data only."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any


SENSITIVE_ACTIONS = frozenset({
    "send_email",
    "publish",
    "financial_write",
    "external_record_modify",
    "webhook_dispatch",
})


@dataclass
class WorkflowStep:
    id: str
    action: str
    draft_only: bool = True
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class WorkflowSpec:
    name: str
    steps: list[WorkflowStep]
    requires_owner_approval: bool = True

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "requires_owner_approval": self.requires_owner_approval,
            "steps": [asdict(step) for step in self.steps],
        }


@dataclass
class WorkflowRun:
    run_id: str
    status: str
    drafts: list[dict[str, Any]]
    executions: list[dict[str, Any]]
    denied: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


class WorkflowEngine:
    def __init__(self, store_dir: Path):
        self.store_dir = Path(store_dir)
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.templates: dict[str, WorkflowSpec] = {}

    def register_template(self, spec: WorkflowSpec) -> None:
        self.templates[spec.name] = spec
        (self.store_dir / f"{spec.name}.json").write_text(json.dumps(spec.to_dict(), indent=2), encoding="utf-8")

    def run(self, spec: WorkflowSpec, *, owner_approved: bool = False, allow_external: bool = False) -> WorkflowRun:
        run_id = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        drafts: list[dict[str, Any]] = []
        executions: list[dict[str, Any]] = []
        denied: list[str] = []
        for step in spec.steps:
            record = {"step": step.id, "action": step.action, "payload": step.payload}
            if step.action in SENSITIVE_ACTIONS and not owner_approved:
                denied.append(f"{step.id}:{step.action}:approval_required")
                continue
            if step.action in SENSITIVE_ACTIONS and not allow_external:
                # Always draft external side-effects unless explicitly allowed.
                drafts.append({**record, "mode": "draft"})
                continue
            if step.draft_only:
                drafts.append({**record, "mode": "draft"})
            else:
                executions.append({**record, "mode": "executed_fixture", "at": datetime.now(UTC).isoformat()})
        status = "completed" if not denied else "completed_with_denials"
        run = WorkflowRun(run_id, status, drafts, executions, denied)
        (self.store_dir / f"run-{run_id}.json").write_text(json.dumps(run.to_dict(), indent=2), encoding="utf-8")
        return run


def crm_fixture_template() -> WorkflowSpec:
    return WorkflowSpec(
        name="crm_followup_draft",
        requires_owner_approval=True,
        steps=[
            WorkflowStep("1", "analyze_sheet", True, {"source": "synthetic_leads.csv"}),
            WorkflowStep("2", "draft_report", True, {"format": "markdown"}),
            WorkflowStep("3", "send_email", True, {"to": "synthetic@example.test"}),
        ],
    )
