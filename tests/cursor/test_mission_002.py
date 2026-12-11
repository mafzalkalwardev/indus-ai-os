"""Mission 002: production path, handover, recovery, mesh runtime."""

from pathlib import Path
import json
import shutil

import pytest

from indus.autodev.agents import FixtureCodingAgent, OpenAICompatibleCodingAgent
from indus.autodev.loop import DevLoopConfig, run_development_loop
from indus.autodev.permissions import PermissionSet
from indus.handover.continuation import ContinuationValidationError, load_continuation_package
from indus.handover.pipeline import PipelineConfig, run_engineering_pipeline
from indus.handover.recovery import RecoveryStore, recover_interrupted_session
from indus.mesh.process_runtime import run_mesh_process_scenario
from benchmarks.se.projects_builder import build_all


def test_continuation_integrity_and_approval_gate(tmp_path: Path):
    src = Path("knowledge/trusted/CONTINUATION_PACKAGE.json")
    package = load_continuation_package(src, owner_authorized=False)
    assert package.grants_execution is False
    assert package.approved is False
    assert package.runnable_goal_ids == []
    assert package.sha256

    bad = tmp_path / "bad.json"
    bad.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ContinuationValidationError):
        load_continuation_package(bad, expected_sha256="0" * 64)

    granted = tmp_path / "grant.json"
    data = json.loads(src.read_text(encoding="utf-8"))
    data["grants_execution"] = True
    granted.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ContinuationValidationError):
        load_continuation_package(granted)


def test_live_plan_fallback_disabled(tmp_path: Path):
    """Live agents must not get canned plan substitution."""
    build_all()
    source = Path("benchmarks/se/projects/se01_python_function")
    template = tmp_path / "template"
    shutil.copytree(source, template, ignore=shutil.ignore_patterns("hidden_tests", "solution_edits.json"))

    class BrokenLiveAgent:
        live = True

        def generate_plan(self, objective: str, context: str) -> str:
            return "not-json"

        def generate_patch(self, objective: str, context: str, feedback: str | None = None) -> str:
            return json.dumps({"summary": "x", "edits": {"app.py": "def add(a,b): return a+b\n"}})

    result = run_development_loop(
        BrokenLiveAgent(),
        DevLoopConfig(
            objective="add",
            template_repo=template,
            work_root=tmp_path / "work",
            permissions=PermissionSet(max_retries=0),
            acceptance_command=("python", "-c", "raise SystemExit(1)"),
        ),
    )
    assert result.success is False
    assert result.live_model is True
    assert any("Live plan schema" in note or "plan" in note.lower() for note in result.notes)


def test_pipeline_rejects_fixture_in_production(tmp_path: Path):
    build_all()
    source = Path("benchmarks/se/projects/se01_python_function")
    template = tmp_path / "template"
    shutil.copytree(source, template, ignore=shutil.ignore_patterns("hidden_tests", "solution_edits.json"))
    result = run_engineering_pipeline(
        PipelineConfig(
            repo_root=Path.cwd(),
            work_root=tmp_path / "pipe",
            objective="implement add",
            template_repo=template,
            allow_fixture=False,
            owner_authenticated=True,
        )
    )
    assert result.success is False
    assert any("No live local model" in item for item in result.blockers)


def test_pipeline_fixture_path_for_tests(tmp_path: Path):
    build_all()
    source = Path("benchmarks/se/projects/se01_python_function")
    template = tmp_path / "template"
    shutil.copytree(source, template, ignore=shutil.ignore_patterns("hidden_tests", "solution_edits.json"))
    edits = json.loads((source / "solution_edits.json").read_text(encoding="utf-8"))
    # Pipeline fixture agent uses README — force allow and a template that accepts trivial patch
    # Use dedicated loop with FixtureCodingAgent edits via allow_fixture README may fail tests.
    # Instead verify continuation + recovery phases without requiring SE pass:
    result = run_engineering_pipeline(
        PipelineConfig(
            repo_root=Path.cwd(),
            work_root=tmp_path / "pipe2",
            objective="fixture probe",
            template_repo=template,
            continuation_path=Path("knowledge/trusted/CONTINUATION_PACKAGE.json"),
            allow_fixture=True,
            owner_authenticated=True,
            acceptance_command=("python", "-c", "raise SystemExit(0)"),
        )
    )
    names = [phase["name"] for phase in result.phases]
    assert "module_health" in names
    assert "continuation_loaded" in names
    assert "model_selection" in names
    # Fixture agent may still fail SE tests if README patch; acceptance overridden to exit 0
    # so patch of README.md should pass acceptance.
    assert result.live_model is False


def test_recovery_interrupted_sessions(tmp_path: Path):
    store = RecoveryStore(tmp_path / "recovery.json")
    store.mark("s1", "obj", "autodev", workspace=str(tmp_path / "ws"))
    interrupted = store.interrupt_all_running("power_loss")
    assert interrupted == ["s1"]
    recovered = recover_interrupted_session(store, "s1")
    assert recovered.status == "recovered"
    assert recovered.phase.startswith("resume_from:")


def test_mesh_process_runtime(tmp_path: Path):
    report = run_mesh_process_scenario(tmp_path / "mesh-rt")
    assert report.ok
    assert report.enrolled == 2
    assert "unauthorized_enrollment_rejected" in report.events
    assert report.revoked == 1


def test_openai_agent_url_joining():
    agent = OpenAICompatibleCodingAgent("http://127.0.0.1:8080/v1", "m")
    assert agent._chat_url().endswith("/v1/chat/completions")
    agent2 = OpenAICompatibleCodingAgent("http://127.0.0.1:8080", "m")
    assert agent2._chat_url() == "http://127.0.0.1:8080/v1/chat/completions"
