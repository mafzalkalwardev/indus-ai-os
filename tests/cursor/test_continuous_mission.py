"""Continuous mission C004–C020 fixture coverage."""

from pathlib import Path
import json

from indus.integration.health import check_cursor_modules
from indus.integration.flags import FeatureFlags, save_feature_flags, load_feature_flags
from indus.toolchain.package_manifest import build_package_manifest, verify_package_manifest
from indus.small_model_opt.engine import optimize_for_small_model, calibrate_confidence
from indus.model_routing.router import ModelRouter, route_for_task
from indus.recommend.engine import TaskProfile
from indus.workforce.orchestrator import WorkforceOrchestrator, WorkItem
from indus.workflows.engine import WorkflowEngine, crm_fixture_template
from indus.control_adapters.panels import build_control_center_snapshot
from indus.autodev.session import SessionStore
from indus.permanent_knowledge.store import KnowledgeStore
from indus.permanent_knowledge.intelligence import research_to_knowledge, promote_to_trusted
from indus.mesh.local_workers import run_local_process_pool
from indus.security_review.suite import run_security_review
from indus.voice_vision.plan import default_plan
from indus.skills.registry import SkillRecord, SkillRegistry
from indus.skills.composition import compose_skills, match_skills
from benchmarks.acceptance.full_harness import run_full_acceptance
import pytest


def test_c004_module_health_and_flags(tmp_path: Path):
    report = check_cursor_modules()
    assert report.ok
    assert "gpu" in report.dependency_graph
    path = tmp_path / "flags.json"
    save_feature_flags(path, FeatureFlags(mesh_api=True))
    flags = load_feature_flags(path)
    assert flags.mesh_api is True


def test_c005_session_persistence(tmp_path: Path):
    store = SessionStore(tmp_path / "sessions.json")
    store.create("s1", "Build feature", ["tests pass"])
    store.pause("s1")
    store2 = SessionStore(tmp_path / "sessions.json")
    store2.resume("s1")
    assert store2.get("s1").status == "active"


def test_c006_small_model_optimization():
    plan = json.dumps({
        "objective": "Add greet",
        "steps": [{"id": "1", "action": "apply_patch", "target": "", "detail": "x"}],
        "success_criteria": ["ok"],
    })
    report = optimize_for_small_model(
        "Add greet",
        [("app.py", "def greet(name): raise NotImplementedError")],
        generator=lambda prompt: plan,
        schema="plan",
        candidates=2,
    )
    assert report.selected is not None
    assert calibrate_confidence(True, True, 1) > 0.5


def test_c007_model_routing(tmp_path: Path):
    router = ModelRouter()
    routed = route_for_task(
        router,
        task=TaskProfile(complexity="routine", need_coding=0.8),
        system_ram_available=6 * 1024**3,
    )
    assert routed
    assert all(item["model_id"] for item in routed)


def test_c008_research_promotion_requires_owner(tmp_path: Path):
    store = KnowledgeStore(tmp_path / "k.sqlite3")
    record = research_to_knowledge(store, topic="rpc", summary="RPC notes", sources=["https://example.test"])
    with pytest.raises(PermissionError):
        promote_to_trusted(store, record.id, owner_approved=False)
    promoted = promote_to_trusted(store, record.id, owner_approved=True)
    assert promoted.trust_tier == "trusted"
    assert promoted.metadata.get("grants_execution") is False


def test_c009_skill_composition(tmp_path: Path):
    registry = SkillRegistry(tmp_path / "skills.json")
    registry.propose(SkillRecord(
        name="patch_apply",
        description="Apply bounded patches",
        version="1",
        input_schema={},
        output_schema={},
        required_capabilities=[],
        dependencies=[],
        resource_requirements={},
        security_restrictions=[],
        test_cases=[],
        handler="noop",
    ))
    matched = match_skills(registry, "apply patch")
    assert matched and matched[0].name == "patch_apply"
    plan = compose_skills(registry, ["patch_apply"], composition_name="dev_loop")
    assert plan.steps and not plan.blocked


def test_c010_workforce_graph():
    orch = WorkforceOrchestrator()
    orch.register("plan", lambda item: {"ok": True, "plan": True})
    orch.register("code", lambda item: {"ok": True, "code": True})
    orch.register("test", lambda item: {"ok": True, "tests": True})
    result = orch.run([
        WorkItem("1", "architect", "plan"),
        WorkItem("2", "software_developer", "code", depends_on=["1"]),
        WorkItem("3", "tester", "test", depends_on=["2"]),
    ])
    assert result.success


def test_c011_local_process_pool():
    results = run_local_process_pool(
        [{"task_id": "a", "role": "tester", "data": {"x": 1}}, {"task_id": "b", "role": "tester", "fail": True}],
        max_workers=2,
    )
    assert len(results) == 2
    assert any(item.ok for item in results) and any(not item.ok for item in results)


def test_c015_c016_c018_adapters(tmp_path: Path):
    plan = default_plan()
    assert "ur" in plan.languages and plan.download_authorized is False
    engine = WorkflowEngine(tmp_path / "wf")
    spec = crm_fixture_template()
    engine.register_template(spec)
    run = engine.run(spec, owner_approved=False)
    assert run.denied and run.drafts
    snap = build_control_center_snapshot(demo=True)
    assert snap.branding["logo"].endswith("logo.svg")
    assert any(panel.id == "module_health" for panel in snap.panels)


def test_c017_package_manifest(tmp_path: Path):
    root = Path.cwd()
    manifest = build_package_manifest(root)
    assert "backend/indus/__init__.py" in manifest.entries
    assert verify_package_manifest(root, manifest) == []
    # Tamper detection
    bad = dict(manifest.to_dict())
    bad["entries"] = {**bad["entries"], "backend/indus/__init__.py": "0" * 64}
    assert verify_package_manifest(root, bad)


def test_c019_security_review(tmp_path: Path):
    report = run_security_review(tmp_path / "sec")
    assert report["passed"] is True


def test_c020_acceptance_fixture(tmp_path: Path):
    report = run_full_acceptance(Path.cwd(), tmp_path / "accept", live=False)
    assert report.live_model is False
    assert report.blocker
    core = {step.name: step.ok for step in report.steps}
    assert core["module_health"] and core["autonomous_dev_loop"] and core["selfdev_module_copy"]
