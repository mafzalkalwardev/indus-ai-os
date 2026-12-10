import asyncio
import hashlib
import json
import os
import subprocess
import struct
from pathlib import Path

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from fastapi.testclient import TestClient
from starlette.requests import Request

from indus.main import create_app
from indus.owner_access import configure_owner


def test_dashboard_model_import_is_owner_guarded_and_registers_verified_artifact(tmp_path, monkeypatch):
    password = "Fixture model import owner password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    monkeypatch.setattr("indus.main.shutil.disk_usage", lambda _: type("Usage", (), {"free": 40 * 1024**3})())
    # Minimal valid GGUF v3 header with no tensors or metadata entries.
    artifact = b"GGUF" + struct.pack("<IQQ", 3, 0, 0)
    headers = {
        "X-Indus-Model-Id": "fixture-model",
        "X-Indus-Model-License": "Fixture license",
        "X-Indus-Model-Provenance": "Local owner supplied test fixture",
        "X-Indus-Model-Context": "128",
        "X-Indus-Model-Kv-Bytes": "16",
        "X-Indus-Model-Template": "llama3",
    }
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        response = client.post("/api/models/import", content=artifact, headers=headers)
        assert response.status_code == 401
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        authenticated = {**headers, "Authorization": "Bearer " + token}
        response = client.post("/api/models/import", content=artifact, headers=authenticated)
        assert response.status_code == 201, response.text

    result = response.json()
    assert result["id"] == "fixture-model"
    assert result["sha256"] == hashlib.sha256(artifact).hexdigest()
    record = json.loads((tmp_path / "config/models.json").read_text())["models"][0]
    assert record["artifact"] == "models/fixture-model.gguf"
    assert record["chat_template"] == "llama3"
    assert record["license"] == "Fixture license"
    assert record["provenance"] == "Local owner supplied test fixture"
    assert (tmp_path / record["artifact"]).read_bytes() == artifact


def test_dashboard_model_import_rejects_non_gguf_without_leaving_artifact(tmp_path, monkeypatch):
    password = "Fixture model import owner password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    monkeypatch.setattr("indus.main.shutil.disk_usage", lambda _: type("Usage", (), {"free": 40 * 1024**3})())
    headers = {
        "X-Indus-Model-Id": "invalid-model",
        "X-Indus-Model-License": "Fixture license",
        "X-Indus-Model-Provenance": "Fixture",
        "Authorization": "Bearer " + "x",
    }
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        headers["Authorization"] = "Bearer " + token
        response = client.post("/api/models/import", content=b"NOPEbad", headers=headers)
    assert response.status_code == 422
    models = tmp_path / "models"
    assert not models.exists() or list(models.iterdir()) == []


def test_dashboard_rejects_overlapping_model_imports_before_writing(tmp_path, monkeypatch):
    password = "Fixture model import owner password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        lock = client.app.state.model_import_slot
        asyncio.run(lock.acquire())
        try:
            response = client.post("/api/models/import", content=b"GGUF", headers={
                "Authorization": "Bearer " + token,
                "X-Indus-Model-Id": "concurrent-model",
                "X-Indus-Model-License": "Fixture",
                "X-Indus-Model-Provenance": "Fixture",
            })
        finally:
            lock.release()
    assert response.status_code == 409
    assert "already in progress" in response.json()["detail"]
    models = tmp_path / "models"
    assert not models.exists() or list(models.iterdir()) == []


def test_dashboard_model_import_rejects_insufficient_initial_disk_space(tmp_path, monkeypatch):
    password = "Fixture model import owner password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    reserve = 10 * 1024**3
    monkeypatch.setattr("indus.main.shutil.disk_usage", lambda _: type("Usage", (), {"free": reserve + 3})())
    artifact = b"GGUF" + struct.pack("<IQQ", 3, 0, 0)
    headers = {
        "X-Indus-Model-Id": "low-space-model",
        "X-Indus-Model-License": "Fixture license",
        "X-Indus-Model-Provenance": "Local owner supplied test fixture",
    }

    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        response = client.post("/api/models/import", content=artifact, headers={
            **headers, "Authorization": "Bearer " + token,
        })

    assert response.status_code == 507
    assert "less than 10 GiB free" in response.json()["detail"]
    models = tmp_path / "models"
    assert not models.exists() or list(models.iterdir()) == []
    assert not (tmp_path / "config" / "models.json").exists()


def test_dashboard_model_import_cleans_temporary_file_if_stream_would_use_reserve(tmp_path, monkeypatch):
    password = "Fixture model import owner password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    reserve = 10 * 1024**3
    free_values = iter((reserve + 4, reserve + 3))
    monkeypatch.setattr("indus.main.shutil.disk_usage", lambda _: type("Usage", (), {"free": next(free_values)})())
    artifact = b"GGUF" + struct.pack("<IQQ", 3, 0, 0)
    headers = {
        "X-Indus-Model-Id": "reserve-model",
        "X-Indus-Model-License": "Fixture license",
        "X-Indus-Model-Provenance": "Local owner supplied test fixture",
    }

    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        response = client.post("/api/models/import", content=artifact, headers={
            **headers, "Authorization": "Bearer " + token,
        })

    assert response.status_code == 507
    assert "stopped to preserve 10 GiB free" in response.json()["detail"]
    models = tmp_path / "models"
    assert not models.exists() or list(models.iterdir()) == []
    assert not (tmp_path / "config" / "models.json").exists()


@pytest.mark.parametrize(("relative_path", "link_check"), [
    ("models", "is_symlink"),
    ("models", "is_junction"),
    ("config", "is_symlink"),
    ("config", "is_junction"),
    ("config/models.json", "is_symlink"),
    ("config/models.json", "is_junction"),
])
def test_dashboard_model_import_rejects_linked_storage_paths(tmp_path, monkeypatch, relative_path, link_check):
    password = "Fixture model import owner password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    linked_path = tmp_path / relative_path
    original_check = getattr(Path, link_check)

    def classify_link(path):
        return path == linked_path or original_check(path)

    monkeypatch.setattr(Path, link_check, classify_link)
    headers = {
        "X-Indus-Model-Id": "linked-path-model",
        "X-Indus-Model-License": "Fixture license",
        "X-Indus-Model-Provenance": "Local owner supplied test fixture",
    }

    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        response = client.post("/api/models/import", content=b"GGUF", headers={
            **headers, "Authorization": "Bearer " + token,
        })

    assert response.status_code == 409
    expected_detail = ("Model manifest must not be a symlink or junction"
                       if relative_path == "config/models.json"
                       else "Model storage directories must remain inside the portable home")
    assert response.json()["detail"] == expected_detail
    models = tmp_path / "models"
    assert not models.exists() or list(models.iterdir()) == []
    assert not (tmp_path / "config" / "models.json").exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows directory junction integration test")
def test_dashboard_model_import_rejects_real_outside_home_junction(tmp_path, monkeypatch):
    password = "Fixture model import owner password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    portable_home = tmp_path / "portable-home"
    portable_home.mkdir()
    target = tmp_path / "outside-models"
    target.mkdir()
    models = portable_home / "models"
    if " " in str(models) or " " in str(target):
        pytest.skip("Temporary path with spaces is unsupported by the mklink fixture command")
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", f"mklink /J {models} {target}"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        pytest.skip(f"Windows directory junction creation unavailable: {result.stderr or result.stdout}")
    try:
        assert models.is_junction()
        configure_owner(portable_home / "runtime-data")
        headers = {
            "X-Indus-Model-Id": "outside-junction-model",
            "X-Indus-Model-License": "Fixture license",
            "X-Indus-Model-Provenance": "Local owner supplied test fixture",
        }
        with TestClient(create_app(portable_home), base_url="http://127.0.0.1:8765") as client:
            token = client.post("/api/auth/login", json={"password": password}).json()["token"]
            response = client.post("/api/models/import", content=b"GGUF", headers={
                **headers, "Authorization": "Bearer " + token,
            })
        assert response.status_code == 409
        assert "portable home" in response.json()["detail"]
        assert list(target.iterdir()) == []
        assert not (portable_home / "config" / "models.json").exists()
    finally:
        models.rmdir()


def test_dashboard_model_import_cancellation_removes_partial_temporary_file(tmp_path, monkeypatch):
    password = "Fixture model import owner password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    monkeypatch.setattr("indus.main.shutil.disk_usage", lambda _: type("Usage", (), {"free": 40 * 1024**3})())
    app = create_app(tmp_path)

    async def exercise_cancellation():
        started_streaming = asyncio.Event()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1:8765") as client:
            token = (await client.post("/api/auth/login", json={"password": password})).json()["token"]

            async def incomplete_upload():
                yield b"GGUF"
                started_streaming.set()
                await asyncio.Event().wait()

            request = asyncio.create_task(client.post("/api/models/import", content=incomplete_upload(), headers={
                "Authorization": "Bearer " + token,
                "X-Indus-Model-Id": "cancelled-model",
                "X-Indus-Model-License": "Fixture license",
                "X-Indus-Model-Provenance": "Local owner supplied test fixture",
            }))
            await asyncio.wait_for(started_streaming.wait(), timeout=3)
            models = tmp_path / "models"
            assert len(list(models.glob(".*.gguf"))) == 1
            request.cancel()
            with pytest.raises(asyncio.CancelledError):
                await request

    asyncio.run(exercise_cancellation())
    models = tmp_path / "models"
    assert not models.exists() or list(models.iterdir()) == []
    assert not (tmp_path / "config" / "models.json").exists()


def test_dashboard_model_import_disconnect_removes_partial_temporary_file(tmp_path, monkeypatch):
    password = "Fixture model import owner password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    monkeypatch.setattr("indus.main.shutil.disk_usage", lambda _: type("Usage", (), {"free": 40 * 1024**3})())
    app = create_app(tmp_path)
    endpoint = next(route.endpoint for route in app.routes
                    if getattr(route, "path", None) == "/api/models/import")
    messages = iter((
        {"type": "http.request", "body": b"GGUF", "more_body": True},
        {"type": "http.disconnect"},
    ))

    async def receive():
        return next(messages)

    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1", "method": "POST", "scheme": "http",
        "path": "/api/models/import", "raw_path": b"/api/models/import", "query_string": b"",
        "headers": [
            (b"host", b"127.0.0.1:8765"),
            (b"x-indus-model-id", b"disconnected-model"),
            (b"x-indus-model-license", b"Fixture license"),
            (b"x-indus-model-provenance", b"Local owner supplied test fixture"),
        ],
        "client": ("testclient", 50000), "server": ("127.0.0.1", 8765),
        "root_path": "", "app": app,
    }

    async def exercise_disconnect():
        with pytest.raises(HTTPException) as error:
            await endpoint(Request(scope, receive))
        assert error.value.status_code == 400

    asyncio.run(exercise_disconnect())
    models = tmp_path / "models"
    assert not models.exists() or list(models.iterdir()) == []
    assert not (tmp_path / "config" / "models.json").exists()
