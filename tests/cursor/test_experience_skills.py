"""Experience learning and skill registry fixtures."""

from pathlib import Path
import pytest

from indus.experience.store import ExperienceStore
from indus.skills.registry import SkillPermissionError, SkillRecord, SkillRegistry


def test_experience_verified_reuse_and_reject_unverified_as_fact(tmp_path: Path):
    store = ExperienceStore(tmp_path / "exp.sqlite3")
    with pytest.raises(ValueError):
        store.record(
            objective="x",
            strategy="y",
            successful_solution="z",
            verification_evidence={},
            completion_status="succeeded",
            lessons=[],
            provenance="model-unverified",
            verified=True,
        )
    store.record(
        objective="Fix clamp_index off-by-one",
        strategy="change > to >=",
        successful_solution="index >= len(items)",
        verification_evidence={"hidden_tests": "pass"},
        completion_status="succeeded",
        lessons=["off-by-one often uses > instead of >="],
        provenance="fixture-verified",
        verified=True,
        confidence=0.95,
        failed_approaches=["rewrite whole function unnecessarily"],
        errors=["IndexError on last element"],
    )
    hits = store.retrieve("off-by-one clamp index bug", verified_only=True)
    assert hits and "off-by-one" in " ".join(hits[0][1].lessons).lower()


def test_skill_staging_approval_and_permission_guard(tmp_path: Path):
    registry = SkillRegistry(tmp_path / "skills.json")
    registry.register_handler("double", lambda payload: {"ok": True, "value": payload["n"] * 2})
    with pytest.raises(SkillPermissionError):
        registry.propose(SkillRecord(
            name="bad",
            description="bad",
            version="1",
            input_schema={},
            output_schema={},
            required_capabilities=["modify_own_permissions"],
            dependencies=[],
            resource_requirements={},
            security_restrictions=[],
            test_cases=[],
            handler="double",
        ))
    skill = registry.propose(SkillRecord(
        name="double",
        description="Double n",
        version="1.0.0",
        input_schema={},
        output_schema={},
        required_capabilities=["compute"],
        dependencies=[],
        resource_requirements={"ram_mb": 8},
        security_restrictions=["no_permission_expansion"],
        test_cases=[{"name": "t", "input": {"n": 2}, "expected": {"ok": True, "value": 4}}],
        handler="double",
    ))
    registry.stage(skill.skill_id)
    registry.run_tests(skill.skill_id)
    registry.approve(skill.skill_id, "owner-token")
    registry.activate(skill.skill_id)
    assert registry.execute(skill.skill_id, {"n": 3})["value"] == 6
    with pytest.raises(SkillPermissionError):
        registry.execute(skill.skill_id, {"modify_own_permissions": True})
    registry.rollback(skill.skill_id)
    with pytest.raises(SkillPermissionError):
        registry.execute(skill.skill_id, {"n": 1})
