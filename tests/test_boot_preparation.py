import hashlib
import json
from pathlib import Path
import subprocess
import sys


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
