import json
import os
from pathlib import Path
import signal
import socket
import sqlite3
import subprocess
import sys
import time

import httpx
import pytest


ROOT = Path(__file__).resolve().parents[1]


def launcher(home, command="serve", backup=None):
    if sys.platform == "win32":
        args = ["powershell.exe", "-NoProfile", "-File",
                str(ROOT / "launchers/windows/start.ps1"), "-HomePath", str(home),
                "-Mode", command]
        return args + (["-BackupPath", str(backup)] if backup else [])
    args = ["sh", str(ROOT / "launchers/linux/start.sh"), "--home", str(home), command]
    return args + (["--backup-to", str(backup)] if backup else [])


def test_portable_launcher_restart_lock_and_backup(tmp_path):
    home = tmp_path / "portable home"
    data = home / "shared space"
    other_home = tmp_path / "other home"
    env = {**os.environ, "INDUS_PYTHON": sys.executable}
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    for directory in (home, other_home):
        config = directory / "config"
        config.mkdir(parents=True)
        (config / "runtime-defaults.json").write_text(json.dumps({
            "data_root": str(data) if directory == other_home else "shared space",
            "port": port,
        }))
    subprocess.run(launcher(home, "prepare"), env=env, cwd=tmp_path, check=True, timeout=20,
                   capture_output=True)
    assert (data / "memory.sqlite3").is_file()

    def launch():
        return subprocess.Popen(
            launcher(home), cwd=tmp_path, env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0,
        )

    def wait_for_api(process, client):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and process.poll() is None:
            try:
                if client.get("/health").json() == {"status": "ok"}:
                    return
            except httpx.TransportError:
                time.sleep(.1)
        if process.poll() is not None:
            pytest.fail(process.communicate()[0])
        pytest.fail("Portable API did not start")

    def stop(process):
        try:
            process.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGTERM)
            output = process.communicate(timeout=15)[0]
            assert "Application shutdown complete" in output, output
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate(timeout=5)

    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=.5, trust_env=False) as client:
        process = launch()
        try:
            wait_for_api(process, client)
            response = client.post("/api/projects/local/conversations", json={"title": "Portable note"})
            assert response.status_code == 201
            path = "/api/projects/local/conversations/" + response.json()["id"]
            blocked = subprocess.run(launcher(other_home, "prepare"), env=env, cwd=tmp_path,
                                     capture_output=True, text=True, timeout=20)
            assert blocked.returncode != 0
            assert "storage is already in use" in blocked.stderr
        finally:
            stop(process)

        snapshot = tmp_path / "snapshot.sqlite3"
        args = launcher(other_home, "backup", snapshot)
        subprocess.run(args, env=env, cwd=tmp_path, check=True, text=True,
                       capture_output=True, timeout=20)
        assert subprocess.run(args, env=env, cwd=tmp_path, capture_output=True, timeout=20).returncode != 0
        with sqlite3.connect(snapshot) as db:
            assert db.execute("PRAGMA quick_check").fetchone() == ("ok",)
            assert db.execute("SELECT title FROM conversations").fetchone() == ("Portable note",)

        process = launch()
        try:
            wait_for_api(process, client)
            assert client.get(path).json()["title"] == "Portable note"
        finally:
            stop(process)
