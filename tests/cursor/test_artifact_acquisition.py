"""Acquisition profiles: plan totals, approval gates, no overwrite, Host A EXTENDED ban."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path.cwd()
ACQUIRE = ROOT / "scripts" / "cursor" / "acquire_artifacts.py"
MANIFEST = ROOT / "deploy" / "artifacts" / "ARTIFACT_MANIFEST.json"
PROFILES = ROOT / "deploy" / "artifacts" / "ACQUISITION_PROFILES.json"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ACQUIRE), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_manifest_policy_no_autodownload_no_invented_checksums():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["policy"]["auto_download"] is False
    assert manifest["policy"]["do_not_invent_checksums"] is True
    assert manifest["policy"]["post_download_sha256_is_not_independent_authenticity"] is True
    for item in manifest["artifacts"]:
        if item.get("sha256"):
            assert len(item["sha256"]) == 64
            assert item.get("checksum_authority"), item["id"]


def test_profiles_have_storage_totals():
    profiles = json.loads(PROFILES.read_text(encoding="utf-8"))
    for name in ("MINIMAL_TECHNICAL", "MINIMAL", "HOST_B", "EXTENDED", "COMPUTE_MESH"):
        profile = profiles["profiles"][name]
        assert profile["bytes_download_known"] > 0
        assert profile["bytes_storage_recommended"] >= profile["bytes_download_known"]
        assert "human_summary" in profile
    assert profiles["profiles"]["MINIMAL_TECHNICAL"]["intelligence_claim"] is False
    tech_ids = profiles["profiles"]["MINIMAL_TECHNICAL"]["artifact_ids"]
    assert all(not item.startswith("model-") for item in tech_ids)


def test_plan_host_b_reports_approval_required():
    proc = _run("plan", "--profile", "HOST_B")
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["profile"] == "HOST_B"
    assert payload["approval_required"] is True
    assert payload["bytes_download_known"] == 7718695590
    assert payload["artifact_count"] >= 8


def test_acquire_refuses_without_approve(tmp_path: Path):
    proc = _run(
        "acquire",
        "--profile",
        "MINIMAL",
        "--ssd-root",
        str(tmp_path / "ssd"),
    )
    assert proc.returncode == 2
    assert "approve-profile" in proc.stderr.lower()


def test_acquire_refuses_without_storage_ack(tmp_path: Path):
    proc = _run(
        "acquire",
        "--profile",
        "MINIMAL",
        "--ssd-root",
        str(tmp_path / "ssd"),
        "--approve-profile",
    )
    assert proc.returncode == 2
    assert "i-understand-storage" in proc.stderr.lower()


def test_extended_forbidden_on_host_a_internal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("INDUS_ALLOW_INTERNAL_ACQUIRE", raising=False)
    # Simulate path containing indus-cursor (Host A project tree)
    fake = tmp_path / "clone" / "indus-cursor" / "INDUS"
    fake.mkdir(parents=True)
    proc = _run(
        "acquire",
        "--profile",
        "EXTENDED",
        "--ssd-root",
        str(fake),
        "--approve-profile",
        "--i-understand-storage",
        "--dry-run",
    )
    assert proc.returncode == 2
    assert "forbidden" in proc.stderr.lower() or "external" in proc.stderr.lower()


def test_dry_run_minimal_lists_destinations(tmp_path: Path):
    ssd = tmp_path / "external-ssd"
    ssd.mkdir()
    proc = _run(
        "acquire",
        "--profile",
        "MINIMAL",
        "--ssd-root",
        str(ssd),
        "--approve-profile",
        "--i-understand-storage",
        "--dry-run",
    )
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    downloadable = [item for item in payload["results"] if item.get("dry_run")]
    assert downloadable
    for item in downloadable:
        assert not Path(item["dest"]).exists()


def test_download_refuses_overwrite(tmp_path: Path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("acquire_artifacts", ACQUIRE)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    dest = tmp_path / "toolchains" / "git" / "MinGit-2.56.1.2-64-bit.zip"
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"existing-owner-file")
    with pytest.raises(FileExistsError):
        mod.download_resumable("https://example.test/x.zip", dest, expected_sha256=None, sha256_url=None)


def test_qwen35_and_qwen4_not_in_download_profiles():
    profiles = json.loads(PROFILES.read_text(encoding="utf-8"))
    blob = json.dumps(profiles)
    assert "model-qwen35-9b" not in blob
    assert "model-qwen4-35b" not in blob
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    by_id = {item["id"]: item for item in manifest["artifacts"]}
    assert by_id["model-qwen35-9b-gguf"]["status"] == "NOT_IN_PROFILE"
    assert by_id["model-qwen4-35b-a3b"]["status"] == "RESEARCH_ONLY"
    assert by_id["continuation-package"]["approved"] is False
