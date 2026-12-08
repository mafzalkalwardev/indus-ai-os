import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_live_staging_and_non_destructive_verification(tmp_path):
    stage = tmp_path / "Live build directory"
    command = [sys.executable, ROOT / "os/debian/prepare_live.py"]
    run = lambda mode: subprocess.run(
        [*command, mode, stage], cwd=tmp_path, text=True, capture_output=True, timeout=15,
    )
    created = run("--stage")
    assert created.returncode == 0, created.stderr
    result = json.loads(created.stdout)
    assert result["shell_syntax_checked"] == (sys.platform == "linux")
    assert result["layout"]["partitions"][2]["format"] == "NTFS"
    logo = "config/includes.chroot/usr/share/pixmaps/indus.svg"
    digest = hashlib.sha256((ROOT / "branding/logo.svg").read_bytes()).hexdigest()
    assert result["sha256"][logo] == digest
    assert run("--stage").returncode != 0
    assert json.loads(run("--verify").stdout)["sha256"] == result["sha256"]
    (stage / logo).write_text("tampered")
    rejected = run("--verify")
    assert rejected.returncode != 0
    assert "does not match checkout" in rejected.stderr


@pytest.mark.skipif(sys.platform != "linux", reason="The installation helper uses Linux mount tools")
def test_install_helper_rejects_host_root_and_stages_vetted_mount_fixture(tmp_path, monkeypatch):
    from test_maintenance import release_content
    from indus.maintenance import sha

    mount = tmp_path / "external fixture"
    mount.mkdir()
    shim = tmp_path / "findmnt"
    shim.write_text("#!/bin/sh\nprintf 'ext4\\n'\n")
    shim.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + ":/usr/bin:/bin")
    monkeypatch.setenv("INDUS_PYTHON", sys.executable)
    archive = tmp_path / "candidate.zip"
    data = release_content("0.1.0rc2")
    archive.write_bytes(data)
    command = ["sh", ROOT / "os/debian/install-runtime.sh"]
    denied = subprocess.run([*command, "/", archive, sha(data)], capture_output=True, text=True, timeout=10)
    assert denied.returncode == 2
    accepted = subprocess.run([*command, mount, archive, sha(data)], capture_output=True, text=True, timeout=20)
    assert accepted.returncode == 0, accepted.stderr
    registry = json.loads((mount / "indus/runtime-data/maintenance/registry.json").read_text())
    assert registry["releases"][sha(data)]["version"] == "0.1.0rc2"
    assert registry["active"] is None
