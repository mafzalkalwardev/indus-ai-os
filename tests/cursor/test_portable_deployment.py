"""Portable deployment: relocatable roots, guards, acquisition dry-run, SSD skeleton."""

from pathlib import Path
import json
import os
import shutil

import pytest

from indus.autodev.agents import FixtureCodingAgent
from indus.deploy.guards import ProductionGuardError, assert_live_agent, production_fixture_forbidden
from indus.deploy.layout import build_ssd_skeleton, resolve_indus_root
from indus.deploy.diagnostics import run_deployment_diagnostics
from indus.handover.continuation import load_continuation_package
from indus.handover.pipeline import PipelineConfig, run_engineering_pipeline
from benchmarks.se.projects_builder import build_all


def test_resolve_indus_root_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    app = tmp_path / "app"
    (app / "backend" / "indus").mkdir(parents=True)
    (app / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    monkeypatch.setenv("INDUS_ROOT", str(app))
    assert resolve_indus_root() == app.resolve()


def test_resolve_indus_root_ssd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("INDUS_ROOT", raising=False)
    ssd = tmp_path / "SSD"
    app = ssd / "app"
    (app / "backend" / "indus").mkdir(parents=True)
    (app / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    monkeypatch.setenv("INDUS_SSD_ROOT", str(ssd))
    assert resolve_indus_root() == app.resolve()


def test_ssd_skeleton_and_drive_letter_independence(tmp_path: Path):
    # Simulate "changed drive letter" by using a different root path.
    root_a = tmp_path / "D_INDUS"
    root_b = tmp_path / "E_INDUS"
    build_ssd_skeleton(root_a)
    build_ssd_skeleton(root_b)
    assert (root_a / "models" / "coding").is_dir()
    assert (root_b / "launchers").is_dir()
    assert (root_a / "README_DEPLOY.txt").exists()


def test_production_rejects_fixture_agent():
    agent = FixtureCodingAgent({"a.py": "x"})
    with pytest.raises(ProductionGuardError):
        production_fixture_forbidden(allow_fixture=False, agent=agent)
    with pytest.raises(ProductionGuardError):
        assert_live_agent(agent)


def test_continuation_remains_unapproved():
    package = load_continuation_package(Path("knowledge/trusted/CONTINUATION_PACKAGE.json"))
    assert package.approved is False
    assert package.grants_execution is False
    assert package.data.get("approved") is False


def test_engineer_path_insufficient_resources_block(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    build_all()
    source = Path("benchmarks/se/projects/se01_python_function")
    template = tmp_path / "template"
    shutil.copytree(source, template, ignore=shutil.ignore_patterns("hidden_tests", "solution_edits.json"))
    # Force zero budget path by not providing live endpoint; production refusal.
    result = run_engineering_pipeline(
        PipelineConfig(
            repo_root=Path.cwd(),
            work_root=tmp_path / "work",
            objective="x",
            template_repo=template,
            allow_fixture=False,
            owner_authenticated=True,
        )
    )
    assert result.success is False
    assert result.live_model is False
    assert any("base-url" in item.lower() or "endpoint" in item.lower() for item in result.blockers)


def test_acquire_list_no_download():
    manifest = json.loads(Path("deploy/artifacts/ARTIFACT_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["policy"]["auto_download"] is False
    assert manifest["policy"]["do_not_invent_checksums"] is True
    downloadable = [
        item
        for item in manifest["artifacts"]
        if item.get("download_url") and item.get("status") == "VERIFIED_UPSTREAM_METADATA"
    ]
    assert downloadable
    # Artifacts without published SHA-256 must keep sha256 null (honesty).
    unset = [item for item in downloadable if item.get("sha256") is None]
    assert unset
    assert all(item.get("checksum_authority") for item in unset)


def test_diagnostics_missing_models_warning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("INDUS_ROOT", str(Path.cwd()))
    report = run_deployment_diagnostics(app_root=Path.cwd(), ssd_root=tmp_path, models_dir=tmp_path / "empty-models")
    assert any("No GGUF" in warning or "models" in warning.lower() for warning in report.warnings) or any(
        check.name == "models_present" and check.ok is False for check in report.checks
    )


def test_technical_diagnostics_tolerate_missing_models(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("INDUS_ROOT", str(Path.cwd()))
    report = run_deployment_diagnostics(
        app_root=Path.cwd(),
        ssd_root=tmp_path,
        models_dir=tmp_path / "empty-models",
        technical_only=True,
    )
    models_check = next(check for check in report.checks if check.name == "models_present")
    assert models_check.ok is True
    assert any("technical verification" in warning.lower() for warning in report.warnings)


def test_acquire_refuses_without_approve(tmp_path: Path):
    import subprocess
    import sys

    proc = subprocess.run(
        [
            sys.executable,
            "scripts/cursor/acquire_artifacts.py",
            "download",
            "--ssd-root",
            str(tmp_path),
            "--artifact-id",
            "mingit-2.56.1.2-64-bit",
        ],
        cwd=Path.cwd(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "approve-download" in proc.stderr.lower()
