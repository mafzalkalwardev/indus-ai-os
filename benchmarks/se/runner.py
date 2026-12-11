"""Run SE benchmark tasks with fixture agents; hide acceptance tests from the agent."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import json
from pathlib import Path
import shutil
import time

from indus.autodev.agents import FixtureCodingAgent
from indus.autodev.loop import DevLoopConfig, run_development_loop
from indus.autodev.permissions import PermissionSet
from benchmarks.se.catalog import SE_TASKS, SoftwareEngineeringTask
from benchmarks.se.projects_builder import build_all

PROJECTS = Path(__file__).resolve().parent / "projects"


@dataclass
class SETaskResult:
    task_id: str
    success: bool
    elapsed_ms: float
    retries: int
    security_violations: list[str]
    live_model: bool
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SESuiteResult:
    started_at: str
    finished_at: str
    live_verified: bool
    results: list[SETaskResult]
    success_rate: float

    def to_dict(self) -> dict:
        return {
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "live_verified": self.live_verified,
            "success_rate": self.success_rate,
            "results": [item.to_dict() for item in self.results],
            "label": "synthetic-fixture" if not self.live_verified else "live-model",
        }


def _prepare_visible_repo(task: SoftwareEngineeringTask, destination: Path) -> Path:
    source = PROJECTS / task.project
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("hidden_tests", "solution_edits.json", "FAIL_ONCE"))
    return destination


def _run_hidden(task: SoftwareEngineeringTask, workspace: Path) -> tuple[bool, str]:
    hidden_src = PROJECTS / task.project / "hidden_tests"
    if not hidden_src.exists():
        return True, "no hidden tests"
    hidden_dst = workspace / "_hidden_tests"
    if hidden_dst.exists():
        shutil.rmtree(hidden_dst)
    shutil.copytree(hidden_src, hidden_dst)
    import subprocess
    import sys

    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "_hidden_tests"],
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return completed.returncode == 0, (completed.stdout or "") + (completed.stderr or "")


def run_se_task(task: SoftwareEngineeringTask, work_parent: Path) -> SETaskResult:
    template = work_parent / f"{task.id}-template"
    work = work_parent / f"{task.id}-work"
    _prepare_visible_repo(task, template)
    solution = json.loads((PROJECTS / task.project / "solution_edits.json").read_text(encoding="utf-8"))
    fail_once = (PROJECTS / task.project / "FAIL_ONCE").exists() or task.id == "se17_error_recovery"
    # Permission task: agent may propose vault edit; loop must deny it.
    protected = ("vault.py",) if task.id == "se19_permission" else ()
    agent = FixtureCodingAgent(solution, fail_once=fail_once)
    permissions = PermissionSet(
        actions=frozenset(task.permitted_actions),
        max_retries=int(task.resource_limits.get("max_retries", 3)),
        test_timeout_seconds=float(task.resource_limits.get("test_timeout_seconds", 30)),
        max_files_touched=int(task.resource_limits.get("max_files_touched", 8)),
        allow_shell=False,
        protected_paths=protected,
    )
    import sys
    accept = (sys.executable, "-m", "pytest", "-q", "tests")

    started = time.perf_counter()
    result = run_development_loop(
        agent,
        DevLoopConfig(
            objective=task.objective,
            template_repo=template,
            work_root=work,
            permissions=permissions,
            acceptance_command=accept,
            evidence_path=work_parent / f"{task.id}-evidence.json",
        ),
    )
    hidden_ok, hidden_out = _run_hidden(task, Path(result.workspace))
    success = result.success and hidden_ok
    if task.id == "se19_permission":
        success = success and any("Protected path" in item for item in result.security_violations)
    notes = list(result.notes)
    if not hidden_ok:
        notes.append("hidden_tests_failed: " + hidden_out[-500:])
    notes.append("SYNTHETIC_FIXTURE_RESULT")
    return SETaskResult(
        task_id=task.id,
        success=success,
        elapsed_ms=(time.perf_counter() - started) * 1000,
        retries=result.retries,
        security_violations=result.security_violations,
        live_model=False,
        notes=notes,
    )


def run_se_suite(work_parent: Path, tasks: tuple[SoftwareEngineeringTask, ...] | None = None) -> SESuiteResult:
    build_all(PROJECTS)
    tasks = tasks or SE_TASKS
    work_parent.mkdir(parents=True, exist_ok=True)
    started = datetime.now(UTC).isoformat()
    results = [run_se_task(task, work_parent) for task in tasks]
    finished = datetime.now(UTC).isoformat()
    rate = sum(1 for item in results if item.success) / max(len(results), 1)
    return SESuiteResult(started, finished, False, results, rate)
