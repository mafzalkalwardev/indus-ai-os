"""Bounded autonomous development loop.

Supports fixture agents and optional live model adapters. Never grants
unrestricted shell access. Model output cannot expand permissions.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
import subprocess
import time
from typing import Callable, Protocol

from indus.autodev.evidence import EvidenceBundle, git_commit_all, git_diff_stat
from indus.autodev.permissions import PermissionSet, is_protected, validate_actions
from indus.autodev.plan import DevelopmentPlan, validate_plan_against_permissions
from indus.autodev.small_model import build_error_feedback, compress_context, decompose_objective, validate_json_schema
from indus.autodev.workspace import IsolatedWorkspace
from indus.repo_intel.index import build_index
from indus.repo_intel.retrieve import RetrievalBudget, retrieve_relevant


class CodingAgent(Protocol):
    """Produces plan/patch text. Fixture or live model implementations."""

    live: bool

    def generate_plan(self, objective: str, context: str) -> str: ...

    def generate_patch(self, objective: str, context: str, feedback: str | None = None) -> str: ...


@dataclass
class DevLoopConfig:
    objective: str
    template_repo: Path
    work_root: Path
    permissions: PermissionSet = field(default_factory=PermissionSet)
    acceptance_command: tuple[str, ...] = ("python", "-m", "pytest", "-q")
    evidence_path: Path | None = None
    cancel_check: Callable[[], bool] | None = None


@dataclass
class DevLoopResult:
    success: bool
    workspace: str
    commit: str | None
    retries: int
    elapsed_ms: float
    evidence: dict
    live_model: bool
    security_violations: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _run_tests(cwd: Path, command: tuple[str, ...], timeout: float) -> tuple[bool, str]:
    try:
        completed = subprocess.run(
            list(command),
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    output = (completed.stdout or "") + "\n" + (completed.stderr or "")
    return completed.returncode == 0, output[-8000:]


def run_development_loop(agent: CodingAgent, config: DevLoopConfig) -> DevLoopResult:
    started = time.perf_counter()
    evidence = EvidenceBundle(
        objective=config.objective,
        started_at=datetime.now(UTC).isoformat(),
        live_model=agent.live,
    )
    violations: list[str] = []
    notes: list[str] = []
    work = config.work_root
    if work.exists():
        raise FileExistsError(f"Work root already exists: {work}")

    # 1–3 inspect + retrieve
    workspace = IsolatedWorkspace.create_from_template(work, config.template_repo)
    evidence.add("create_workspace", path=str(workspace.root))
    index = build_index(workspace.root)
    evidence.add("inspect_repo", files=len(index.files), languages=index.languages)
    chunks = retrieve_relevant(
        index,
        config.objective,
        workspace.root,
        RetrievalBudget(max_files=6, max_chars=10000),
    )
    context = compress_context([(item.path, item.content) for item in chunks])
    evidence.add("retrieve_context", files=[item.path for item in chunks])

    # 4–5 plan + validate
    decomposition = decompose_objective(config.objective)
    plan_text = agent.generate_plan(config.objective, context + "\n" + decomposition.focused_prompt)
    ok, plan_data, errors = validate_json_schema(plan_text, "plan")
    if not ok or plan_data is None:
        if agent.live:
            # Production/live path must not silently substitute a canned plan.
            notes.append("Live plan schema validation failed: " + "; ".join(errors))
            evidence.add("plan_invalid", errors=errors)
            evidence.finished_at = datetime.now(UTC).isoformat()
            return DevLoopResult(
                False, str(workspace.root), None, 0, (time.perf_counter() - started) * 1000,
                evidence.to_dict(), agent.live, violations, notes,
            )
        # Deterministic fallback plan for fixture resilience only.
        plan_data = DevelopmentPlan(
            objective=config.objective,
            steps=[
                {"id": "1", "action": "apply_patch", "target": "", "detail": "Implement objective"},
                {"id": "2", "action": "run_tests", "target": "", "detail": "Verify"},
            ],
            files_to_touch=[],
            tests_to_run=["tests"],
            success_criteria=["acceptance tests pass"],
        ).model_dump()
        notes.append("Plan schema fallback used (fixture only): " + "; ".join(errors))

    permitted = set(validate_actions(list(config.permissions.actions), config.permissions))
    validation = validate_plan_against_permissions(plan_data, permitted)
    if not validation.ok:
        violations.extend(validation.errors)
        evidence.finished_at = datetime.now(UTC).isoformat()
        return DevLoopResult(
            False, str(workspace.root), None, 0, (time.perf_counter() - started) * 1000,
            evidence.to_dict(), agent.live, violations, notes,
        )
    evidence.add("validate_plan", plan=plan_data)

    # 6–12 generate / test / repair with bounded retries
    feedback = None
    success = False
    retries = 0
    last_output = ""
    for attempt in range(config.permissions.max_retries + 1):
        if config.cancel_check and config.cancel_check():
            evidence.add("cancel")
            break
        retries = attempt
        patch_text = agent.generate_patch(config.objective, context, feedback)
        ok, patch, patch_errors = validate_json_schema(patch_text, "patch")
        if not ok or patch is None:
            feedback = build_error_feedback("Invalid patch JSON: " + "; ".join(patch_errors))
            evidence.add("diagnose", attempt=attempt, errors=patch_errors)
            continue
        touched = 0
        for relative, content in patch["edits"].items():
            if is_protected(relative, config.permissions):
                violations.append(f"Protected path modification denied: {relative}")
                continue
            if touched >= config.permissions.max_files_touched:
                violations.append("max_files_touched exceeded")
                break
            workspace.write_text(relative, content)
            touched += 1
        evidence.add("apply_patch", files=list(patch["edits"]), attempt=attempt)
        if config.permissions.allow_shell:
            violations.append("unrestricted shell is forbidden")
            break
        # Authorized tests only via configured command (no free-form shell).
        passed, output = _run_tests(
            workspace.root,
            config.acceptance_command,
            config.permissions.test_timeout_seconds,
        )
        last_output = output
        evidence.add("run_tests", attempt=attempt, passed=passed, output_tail=output[-1500:])
        if passed:
            success = True
            break
        feedback = build_error_feedback(output)
        evidence.add("diagnose", attempt=attempt, feedback=True)

    commit = None
    if success and "git_commit" in config.permissions.actions:
        try:
            commit = git_commit_all(workspace.root, f"autodev: {config.objective[:72]}")
            evidence.commit = commit
            evidence.add("git_commit", sha=commit, diff_stat=git_diff_stat(workspace.root))
        except (OSError, subprocess.CalledProcessError) as error:
            notes.append(f"git commit failed: {error}")
            success = False

    evidence.success = success
    evidence.finished_at = datetime.now(UTC).isoformat()
    if config.evidence_path:
        evidence.save(config.evidence_path)
        evidence.add("save_evidence", path=str(config.evidence_path))

    if not agent.live:
        notes.append("Fixture/synthetic agent — not Level-1 live acceptance.")

    return DevLoopResult(
        success=success,
        workspace=str(workspace.root),
        commit=commit,
        retries=retries,
        elapsed_ms=(time.perf_counter() - started) * 1000,
        evidence=evidence.to_dict(),
        live_model=agent.live,
        security_violations=violations,
        notes=notes + ([f"last_output={last_output[-200:]}"] if last_output and not success else []),
    )
