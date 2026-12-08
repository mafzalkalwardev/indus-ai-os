import io
import json
import zipfile

from fastapi.testclient import TestClient
import pytest

from indus.main import create_app
from indus.maintenance import Maintenance, MaintenanceError, sha


def plugin_content(operation="upper", capability="text.transform", expected="ALPHA", version="1.0.0"):
    return json.dumps({
        "id": "sample-plugin", "name": "Text example", "version": version, "channel": "development",
        "runtime_api": 1, "capability": capability, "operation": operation,
        "tests": [{"input": "Alpha", "expected": expected}],
    }).encode()


def release_content(version, invalid_path=False, invalid_python=False):
    files = {"backend/indus/__main__.py": b"pass\n",
             "backend/indus/main.py": b"if :\n" if invalid_python else b"pass\n",
             "frontend/dist/index.html": b"<!doctype html><title>Fixture</title>",
             "requirements.txt": b""}
    if invalid_path:
        files["../../outside.txt"] = b"unsafe"
    manifest = {"version": version, "channel": "beta", "runtime_api": 1,
                "files": {name: sha(data) for name, data in files.items()}}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
        archive.writestr("release-manifest.json", json.dumps(manifest))
    return buffer.getvalue()


def stage(root, manager, kind, data):
    path = root / "candidate"
    path.write_bytes(data)
    digest = sha(data)
    manager.stage(kind, path, digest)
    return digest


def test_declarative_plugin_verification_revocation_prevention_and_rollback(tmp_path):
    home = tmp_path / "portable"
    manager = Maintenance(home / "runtime-data")
    old = stage(tmp_path, manager, "plugin", plugin_content())
    manager.activate("plugin", old)
    assert manager.run_plugin("sample-plugin", "hello") == "HELLO"
    with pytest.raises(MaintenanceError, match="fixture failed"):
        stage(tmp_path, manager, "plugin", plugin_content(expected="incorrect"))
    with pytest.raises(MaintenanceError, match="expand plugin permissions"):
        stage(tmp_path, manager, "plugin", plugin_content("count", "text.statistics", "5", "1.1.0"))
    updated = stage(tmp_path, manager, "plugin", plugin_content("lower", expected="alpha", version="1.1.0"))
    manager.activate("plugin", updated)
    assert manager.run_plugin("sample-plugin", "HELLO") == "hello"
    manager.rollback("plugin", "sample-plugin")
    client = TestClient(create_app(home), base_url="http://127.0.0.1:8765")
    info = client.get("/api/maintenance").json()["plugins"]["sample-plugin"]
    assert info["version"] == "1.0.0"
    assert client.post("/api/maintenance/plugins/sample-plugin/run", json={"text": "hello"}).json() == {
        "text": "HELLO",
    }


def test_failed_update_preserves_active_release_and_rollback(tmp_path):
    manager = Maintenance(tmp_path / "data")
    first = stage(tmp_path, manager, "release", release_content("0.1.0rc1"))
    manager.activate("release", first)
    with pytest.raises(MaintenanceError, match="invalid path"):
        stage(tmp_path, manager, "release", release_content("0.1.0rc2", invalid_path=True))
    with pytest.raises(MaintenanceError, match="validated"):
        stage(tmp_path, manager, "release", release_content("0.1.0rc2", invalid_python=True))
    assert manager.state()["active"] == first
    assert not (tmp_path / "outside.txt").exists()
    second = stage(tmp_path, manager, "release", release_content("0.1.0rc2"))
    manager.activate("release", second)
    staged = manager.prepare_release(second)
    (staged / "backend/indus/name_collision.py").write_text("pass")
    with pytest.raises(MaintenanceError, match="unexpected"):
        manager.prepare_release(second)
    manager.rollback("release")
    assert manager.state()["active"] == first
    assert manager.prepare_release(first).is_dir()
