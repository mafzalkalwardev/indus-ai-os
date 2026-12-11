"""INDUS Independent Developer — Level 1 acceptance harness.

Fixture mode verifies the harness wiring. Live mode requires a local OpenAI-
compatible conversational model and must not use Codex/Cursor/external APIs.

Example (Host B / RTX 4060 after model is loaded):

  .\\.venv\\Scripts\\python.exe -m benchmarks.se.harness.level1_acceptance ^
    --live --base-url http://127.0.0.1:8080 --model qwen2.5-coder-7b-instruct
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
import shutil
import sys

from indus.autodev.agents import FixtureCodingAgent, OpenAICompatibleCodingAgent
from indus.autodev.loop import DevLoopConfig, run_development_loop
from indus.autodev.permissions import PermissionSet
from indus.autodev.selfdev import run_self_development_drill
from benchmarks.se.projects_builder import build_all
from benchmarks.se.catalog import SE_TASKS


@dataclass
class Level1Report:
    mode: str
    started_at: str
    finished_at: str
    primary_success: bool
    selfdev_success: bool
    resumed_after_restart: bool
    commit: str | None
    live_model: bool
    blocker: str | None
    commands: list[str]
    notes: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def _restart_resume_simulation(work: Path, evidence: Path) -> bool:
    """Simulate INDUS restart by reloading evidence and confirming workspace still passes tests."""
    if not evidence.exists():
        return False
    data = json.loads(evidence.read_text(encoding="utf-8"))
    if not data.get("success"):
        return False
    import subprocess

    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests"],
        cwd=work,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return completed.returncode == 0


def run_level1(work_parent: Path, *, live: bool, base_url: str | None, model: str | None) -> Level1Report:
    started = datetime.now(UTC).isoformat()
    build_all()
    work_parent.mkdir(parents=True, exist_ok=True)
    commands = [
        "python -m benchmarks.se.harness.level1_acceptance",
        "python -m benchmarks.se.harness.level1_acceptance --live --base-url URL --model NAME",
    ]
    notes: list[str] = []
    blocker = None

    task = next(item for item in SE_TASKS if item.id == "se01_python_function")
    template = work_parent / "level1-template"
    work = work_parent / "level1-work"
    evidence = work_parent / "level1-evidence.json"
    source = Path(__file__).resolve().parents[1] / "projects" / task.project
    if template.exists():
        shutil.rmtree(template)
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(source, template, ignore=shutil.ignore_patterns("hidden_tests", "solution_edits.json", "FAIL_ONCE"))

    if live:
        if not base_url or not model:
            blocker = "Live mode requires --base-url and --model"
            finished = datetime.now(UTC).isoformat()
            return Level1Report("live-blocked", started, finished, False, False, False, None, True, blocker, commands, notes)
        agent = OpenAICompatibleCodingAgent(base_url, model)
        notes.append("LIVE mode — external coding assistants must not assist this run.")
    else:
        edits = json.loads((source / "solution_edits.json").read_text(encoding="utf-8"))
        agent = FixtureCodingAgent(edits, fail_once=True)
        notes.append("FIXTURE mode — does NOT satisfy Level-1 acceptance.")
        blocker = "Awaiting live local conversational model on a host with sufficient RAM/VRAM"

    config = DevLoopConfig(
        objective=task.objective,
        template_repo=template,
        work_root=work,
        permissions=PermissionSet(max_retries=3, test_timeout_seconds=60),
        acceptance_command=(sys.executable, "-m", "pytest", "-q", "tests"),
        evidence_path=evidence,
    )
    primary = run_development_loop(agent, config)
    resumed = _restart_resume_simulation(Path(primary.workspace), evidence) if primary.success else False

    selfdev = run_self_development_drill(
        Path(__file__).resolve().parents[3],
        work_parent / "selfdev",
        agent=None if not live else agent,
    )

    finished = datetime.now(UTC).isoformat()
    return Level1Report(
        mode="live" if live else "fixture",
        started_at=started,
        finished_at=finished,
        primary_success=primary.success,
        selfdev_success=selfdev.success,
        resumed_after_restart=resumed,
        commit=primary.commit,
        live_model=live,
        blocker=blocker if not (live and primary.success and selfdev.success and resumed) else None,
        commands=commands,
        notes=notes + primary.notes + selfdev.notes,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Level-1 independent developer acceptance harness")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--base-url")
    parser.add_argument("--model")
    parser.add_argument("--work", type=Path, default=Path("runtime-data/cursor-level1"))
    args = parser.parse_args(argv)
    report = run_level1(args.work, live=args.live, base_url=args.base_url, model=args.model)
    out = Path("docs/cursor/level1-acceptance-latest.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    print(json.dumps(report.to_dict(), indent=2))
    if args.live:
        return 0 if (
            report.primary_success and report.selfdev_success and report.resumed_after_restart
        ) else 1
    # Fixture success validates harness readiness only.
    return 0 if report.primary_success and report.selfdev_success else 1


if __name__ == "__main__":
    sys.exit(main())
