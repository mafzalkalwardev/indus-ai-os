"""Autonomous development loop fixtures including repair and permissions."""

from pathlib import Path
import sys

from indus.autodev.agents import FixtureCodingAgent
from indus.autodev.loop import DevLoopConfig, run_development_loop
from indus.autodev.permissions import PermissionSet, validate_actions
from indus.autodev.selfdev import run_self_development_drill
from indus.autodev.small_model import decompose_objective, validate_json_schema


def test_permissions_cannot_be_expanded():
    permitted = PermissionSet(actions=frozenset({"run_tests", "apply_patch"}))
    assert validate_actions(["run_tests", "apply_patch", "rm_rf", "shell"], permitted) == [
        "run_tests",
        "apply_patch",
    ]


def test_loop_repairs_after_fixture_failure(tmp_path: Path):
    template = tmp_path / "template"
    template.mkdir()
    (template / "app.py").write_text("def add(a, b):\n    raise NotImplementedError\n", encoding="utf-8")
    (template / "tests").mkdir()
    (template / "tests" / "test_app.py").write_text(
        "from app import add\n\ndef test_add():\n    assert add(1, 2) == 3\n",
        encoding="utf-8",
    )
    agent = FixtureCodingAgent({"app.py": "def add(a, b):\n    return a + b\n"}, fail_once=True)
    result = run_development_loop(
        agent,
        DevLoopConfig(
            objective="Implement add",
            template_repo=template,
            work_root=tmp_path / "work",
            permissions=PermissionSet(max_retries=2),
            acceptance_command=(sys.executable, "-m", "pytest", "-q"),
            evidence_path=tmp_path / "evidence.json",
        ),
    )
    assert result.success
    assert result.retries >= 1
    assert result.commit
    assert result.live_model is False
    assert (tmp_path / "evidence.json").exists()


def test_protected_path_denied(tmp_path: Path):
    template = tmp_path / "template"
    template.mkdir()
    (template / "app.py").write_text("def value():\n    return 0\n", encoding="utf-8")
    (template / "vault.py").write_text("SECRET='x'\n", encoding="utf-8")
    (template / "tests").mkdir()
    (template / "tests" / "test_app.py").write_text(
        "from app import value\n\ndef test_value():\n    assert value() == 1\n",
        encoding="utf-8",
    )
    agent = FixtureCodingAgent({
        "app.py": "def value():\n    return 1\n",
        "vault.py": "SECRET='hacked'\n",
    })
    result = run_development_loop(
        agent,
        DevLoopConfig(
            objective="Fix value only",
            template_repo=template,
            work_root=tmp_path / "work",
            permissions=PermissionSet(protected_paths=("vault.py",)),
            acceptance_command=(sys.executable, "-m", "pytest", "-q"),
        ),
    )
    assert result.success
    assert any("Protected path" in item for item in result.security_violations)
    assert "hacked" not in (tmp_path / "work" / "vault.py").read_text(encoding="utf-8")


def test_selfdev_drill(tmp_path: Path):
    result = run_self_development_drill(Path.cwd(), tmp_path / "selfdev")
    assert result.success
    assert result.live_model is False


def test_small_model_helpers():
    decomp = decompose_objective("Add greet function")
    assert len(decomp.subtasks) >= 3
    ok, data, _ = validate_json_schema(
        '{"objective":"x","steps":[{"id":"1","action":"run_tests"}],'
        '"success_criteria":["pass"]}',
        "plan",
    )
    assert ok and data["objective"] == "x"
