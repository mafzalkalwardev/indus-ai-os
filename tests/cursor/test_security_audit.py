"""Disposable security fixtures for C001 independent audit findings.

Uses synthetic credentials only. Does not perform external testing.
"""

from pathlib import Path

from fastapi.testclient import TestClient

from indus.main import create_app
from indus.tool_broker import ToolBroker
from indus.tool_providers import ToolDenied, ToolInput, checked_path


def test_s1_uninitialized_owner_permits_api(tmp_path: Path):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        response = client.get("/api/auth/status")
        assert response.status_code == 200
        body = response.json()
        assert body["required"] is False


def test_s3_approval_token_is_one_use(tmp_path: Path):
    home = tmp_path / "home"
    data = tmp_path / "data"
    home.mkdir()
    data.mkdir()
    (home / "config").mkdir()
    policy = home / "config" / "tool-policy.json"
    policy.write_text(
        '{"enabled": true, "projects": {"local": ["files.read"]}, '
        '"browser_origins": {}, "desktop_windows": {}}',
        encoding="utf-8",
    )
    workspace = data / "workspaces" / "local"
    workspace.mkdir(parents=True)
    (workspace / "note.txt").write_text("hello", encoding="utf-8")
    broker = ToolBroker(home, data)
    request = ToolInput(action="files.read", path="note.txt")
    token, _preview = broker.prepare("local", request, session=b"session")
    first = broker.take("local", token, b"session")
    assert first.action == "files.read"
    try:
        broker.take("local", token, b"session")
        raised = False
    except ToolDenied:
        raised = True
    assert raised


def test_s4_checked_path_rejects_traversal(tmp_path: Path):
    root = tmp_path / "workspace"
    root.mkdir()
    try:
        checked_path(root, "../outside.txt")
        ok = True
    except ToolDenied:
        ok = False
    assert ok is False


def test_s11_foreign_host_rejected(tmp_path: Path):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        response = client.get("/health", headers={"Host": "evil.example"})
        assert response.status_code == 400
