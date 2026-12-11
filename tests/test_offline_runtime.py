import hashlib
from pathlib import Path
import runpy
import subprocess
import sys


SCRIPT = Path(__file__).resolve().parents[1] / "launchers/offline_runtime.py"


def test_wheelhouse_verification_precedes_environment_creation(tmp_path, monkeypatch):
    scope = runpy.run_path(str(SCRIPT))
    prepare, verify = scope["prepare"], scope["verify"]
    calls = []

    def download(*command):
        assert "--only-binary=:all:" in command
        destination = command[command.index("--dest") + 1]
        wheel = destination / "fixture-1.0-py3-none-any.whl"
        wheel.write_bytes(b"fixture wheel bytes")
        calls.append(command)

    monkeypatch.setitem(prepare.__globals__, "run", download)
    wheelhouse = tmp_path / "portable wheels"
    prepared = prepare(wheelhouse)
    expected = prepared["manifest_sha256"]
    assert len(calls) == 1
    assert verify(wheelhouse, expected)["wheels"] == {
        "fixture-1.0-py3-none-any.whl": hashlib.sha256(b"fixture wheel bytes").hexdigest(),
    }

    venv = tmp_path / "unused venv"
    command = [sys.executable, SCRIPT, "install", wheelhouse, "--venv", venv, "--manifest-sha256"]
    rejected = subprocess.run([*command, "1" * 64], capture_output=True, text=True, timeout=10)
    assert rejected.returncode == 1 and "manifest SHA-256 mismatch" in rejected.stderr
    assert not venv.exists()
    (wheelhouse / "fixture-1.0-py3-none-any.whl").write_bytes(b"wrong wheel")
    rejected = subprocess.run([*command, expected], capture_output=True, text=True, timeout=10)
    assert rejected.returncode == 1 and "expected files" in rejected.stderr
    assert not venv.exists()
