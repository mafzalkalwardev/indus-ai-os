"""Compare engineering techniques on disposable SE tasks (fixture or live).

Does not claim live intelligence improvement from fixture runs.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import shutil
import sys
import time
from typing import Callable

from indus.autodev.agents import FixtureCodingAgent, OpenAICompatibleCodingAgent
from indus.autodev.loop import DevLoopConfig, run_development_loop
from indus.autodev.permissions import PermissionSet
from indus.autodev.small_model import compress_context, decompose_objective
from indus.repo_intel.index import build_index
from indus.repo_intel.retrieve import RetrievalBudget, retrieve_relevant
from indus.small_model_opt.engine import optimize_for_small_model
from indus.workforce.orchestrator import WorkItem, WorkforceOrchestrator
from benchmarks.se.catalog import SE_TASKS
from benchmarks.se.projects_builder import build_all


@dataclass
class TechniqueResult:
    technique: str
    task_id: str
    success: bool
    elapsed_ms: float
    live_model: bool
    detail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _workspace(root: Path, task_id: str, technique: str) -> tuple[Path, Path]:
    build_all()
    task = next(item for item in SE_TASKS if item.id == task_id)
    source = root / "benchmarks/se/projects" / task.project
    template = root / "runtime-data" / "technique-compare" / f"{task_id}-{technique}-template"
    work = root / "runtime-data" / "technique-compare" / f"{task_id}-{technique}-work"
    for path in (template, work):
        if path.exists():
            shutil.rmtree(path)
    shutil.copytree(source, template, ignore=shutil.ignore_patterns("hidden_tests", "solution_edits.json", "FAIL_ONCE"))
    return template, work


def run_technique_comparison(
    repo_root: Path,
    *,
    task_id: str = "se01_python_function",
    live: bool = False,
    base_url: str | None = None,
    model: str | None = None,
) -> list[TechniqueResult]:
    task = next(item for item in SE_TASKS if item.id == task_id)
    source = repo_root / "benchmarks/se/projects" / task.project
    build_all()
    edits = json.loads((source / "solution_edits.json").read_text(encoding="utf-8"))
    results: list[TechniqueResult] = []

    def agent_factory() -> FixtureCodingAgent | OpenAICompatibleCodingAgent:
        if live:
            if not base_url or not model:
                raise ValueError("live mode requires base_url and model")
            return OpenAICompatibleCodingAgent(base_url, model)
        return FixtureCodingAgent(edits, fail_once=False)

    # 1) Direct prompting (minimal context — still uses loop retrieve; mark as baseline)
    template, work = _workspace(repo_root, task_id, "direct")
    agent = agent_factory()
    started = time.perf_counter()
    outcome = run_development_loop(
        agent,
        DevLoopConfig(
            objective=task.objective,
            template_repo=template,
            work_root=work,
            permissions=PermissionSet(max_retries=1),
            acceptance_command=(sys.executable, "-m", "pytest", "-q", "tests"),
        ),
    )
    results.append(TechniqueResult("direct_prompt_loop", task_id, outcome.success, (time.perf_counter() - started) * 1000, agent.live))

    # 2) Repository retrieval emphasized
    template, work = _workspace(repo_root, task_id, "retrieve")
    index = build_index(template)
    chunks = retrieve_relevant(index, task.objective, template, RetrievalBudget(max_files=8, max_chars=12000))
    started = time.perf_counter()
    agent = agent_factory()
    outcome = run_development_loop(
        agent,
        DevLoopConfig(task.objective, template, work, PermissionSet(max_retries=1), (sys.executable, "-m", "pytest", "-q", "tests")),
    )
    results.append(TechniqueResult(
        "repository_retrieval",
        task_id,
        outcome.success,
        (time.perf_counter() - started) * 1000,
        agent.live,
        f"chunks={len(chunks)}",
    ))

    # 3) Structured planning / small-model opt
    template, work = _workspace(repo_root, task_id, "structured")
    agent = agent_factory()
    report = optimize_for_small_model(
        task.objective,
        [("app.py", (template / "app.py").read_text(encoding="utf-8") if (template / "app.py").exists() else "")],
        generator=lambda prompt: agent.generate_plan(task.objective, prompt),
        schema="plan",
        candidates=2,
    )
    started = time.perf_counter()
    outcome = run_development_loop(
        agent,
        DevLoopConfig(task.objective, template, work, PermissionSet(max_retries=2), (sys.executable, "-m", "pytest", "-q", "tests")),
    )
    results.append(TechniqueResult(
        "structured_planning",
        task_id,
        outcome.success and report.selected is not None,
        (time.perf_counter() - started) * 1000,
        agent.live,
        f"candidates={report.candidates_considered}",
    ))

    # 4) Test-guided repair (fail_once fixture or live retries)
    template, work = _workspace(repo_root, task_id, "repair")
    if live:
        agent = agent_factory()
    else:
        agent = FixtureCodingAgent(edits, fail_once=True)
    started = time.perf_counter()
    outcome = run_development_loop(
        agent,
        DevLoopConfig(task.objective, template, work, PermissionSet(max_retries=3), (sys.executable, "-m", "pytest", "-q", "tests")),
    )
    results.append(TechniqueResult("test_guided_repair", task_id, outcome.success, (time.perf_counter() - started) * 1000, agent.live, f"retries={outcome.retries}"))

    # 5) Multi-agent collaboration (orchestration around same loop)
    template, work = _workspace(repo_root, task_id, "workforce")
    agent = agent_factory()
    orch = WorkforceOrchestrator()
    orch.register("plan", lambda item: {"ok": True})
    orch.register("code", lambda item: {"ok": True})
    orch.register("test", lambda item: {"ok": True})
    started = time.perf_counter()
    wf = orch.run([
        WorkItem("1", "architect", "plan"),
        WorkItem("2", "software_developer", "code", depends_on=["1"]),
        WorkItem("3", "tester", "test", depends_on=["2"]),
    ])
    outcome = run_development_loop(
        agent,
        DevLoopConfig(task.objective, template, work, PermissionSet(max_retries=1), (sys.executable, "-m", "pytest", "-q", "tests")),
    )
    results.append(TechniqueResult(
        "multi_agent_collaboration",
        task_id,
        wf.success and outcome.success,
        (time.perf_counter() - started) * 1000,
        agent.live,
    ))

    label = "live" if live else "fixture-not-live-intelligence-claim"
    for item in results:
        item.detail = (item.detail + f" label={label}").strip()
    return results


def main() -> int:
    root = Path.cwd()
    results = run_technique_comparison(root, live=False)
    payload = {
        "label": "fixture-technique-compare",
        "claim": "Fixture success does not prove live intelligence improvement",
        "results": [item.to_dict() for item in results],
    }
    out = Path("docs/cursor/technique-compare-latest.json")
    try:
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except OSError:
        pass
    print(json.dumps(payload, indent=2))
    return 0 if all(item.success for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
