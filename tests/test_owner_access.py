import hashlib
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from indus.main import create_app
from indus import owner_access
from indus.owner_access import configure_owner
from indus.vault import open_vault, save_vault


def test_one_time_setup_locks_workspace_and_persists_owner(tmp_path):
    code = "A" * 43
    password = "Disposable setup passphrase"
    payload = {"token": code, "password": password, "confirmation": password}
    base = "http://127.0.0.1:8765"
    path = "/api/auth/setup"
    app = create_app(tmp_path, owner_setup_digest=hashlib.sha256(code.encode()).digest())
    with TestClient(app, base_url=base) as client:
        assert client.get("/api/auth/status").json()["setup"] == "ready"
        assert client.get("/api/projects").status_code == 401
        assert client.post(path, json=payload, headers={"Origin": "http://127.0.0.1:1"}).status_code == 403
        assert client.post(path, json=payload | {"token": "B" * 43}).status_code == 403
        assert client.post(path, json=payload | {"confirmation": "wrong"}).status_code == 400
        assert client.post(path, json=payload).status_code == 204
        assert client.post(path, json=payload).status_code == 401
        assert client.get("/api/projects").status_code == 401
        assert client.post("/api/auth/login", json={"password": password}).status_code == 200
    record = (tmp_path / "runtime-data/owner-auth.json").read_text()
    assert password not in record and code not in record
    with TestClient(create_app(tmp_path), base_url=base) as restarted:
        assert restarted.get("/api/auth/status").json() == {"required": True, "authenticated": False}
        assert restarted.post("/api/auth/login", json={"password": password}).status_code == 200


def test_expired_setup_stays_locked(tmp_path, monkeypatch):
    monkeypatch.setattr("indus.owner_access.SETUP_SECONDS", 0)
    code = "A" * 43
    app = create_app(tmp_path, owner_setup_digest=hashlib.sha256(code.encode()).digest())
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/auth/status").json()["setup"] == "expired"
        assert client.get("/api/projects").status_code == 401
        password = "Disposable setup passphrase"
        assert client.post("/api/auth/setup", json={
            "token": code, "password": password, "confirmation": password,
        }).status_code == 403


def test_owner_authentication_protects_api_and_revokes_session(tmp_path, monkeypatch):
    data = tmp_path / "runtime-data"
    password = "Long fixture password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(data)
    assert password not in (data / "owner-auth.json").read_text()
    base = "http://127.0.0.1:8765"
    app = create_app(tmp_path)
    with TestClient(app, base_url=base) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/auth/status").json() == {"required": True, "authenticated": False}
        for path in ["/api/projects", "/api/models", "/docs", "/api/maintenance"]:
            assert client.get(path).status_code == 401
        assert client.post("/api/tools/stop/all").status_code == 401
        assert client.post("/api/auth/login", json={"password": password},
                           headers={"Origin": "http://127.0.0.1:9999"}).status_code == 403
        invalid = client.post("/api/auth/login", json={"password": "private short"})
        assert invalid.status_code == 401 and "private short" not in invalid.text
        assert client.post("/api/auth/login", json={"password": password}).status_code == 429
    with TestClient(create_app(tmp_path), base_url=base) as client:
        login = client.post("/api/auth/login", json={"password": password})
        assert login.status_code == 200 and login.headers["Cache-Control"] == "no-store"
        token = login.json()["token"]
        headers = {"Authorization": "Bearer " + token}
        assert client.get("/api/projects", headers=headers).status_code == 200
        assert client.post("/api/auth/logout", headers=headers).status_code == 204
        assert client.get("/api/projects", headers=headers).status_code == 401
        second = client.post("/api/auth/login", json={"password": password}).json()["token"]
    with TestClient(create_app(tmp_path), base_url=base) as client:
        assert client.get("/api/projects", headers={"Authorization": "Bearer " + second}).status_code == 401


def test_owner_session_idle_and_absolute_expiry_boundaries(tmp_path, monkeypatch):
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(owner_access, "time", SimpleNamespace(monotonic=lambda: clock.now))
    password = "Disposable session boundary passphrase"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    base = "http://127.0.0.1:8765"
    with TestClient(create_app(tmp_path), base_url=base) as client:
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        headers = {"Authorization": "Bearer " + token}

        clock.now += 1799
        assert client.get("/api/projects", headers=headers).status_code == 200
        clock.now += 1800
        assert client.get("/api/projects", headers=headers).status_code == 401

        started = clock.now
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        headers = {"Authorization": "Bearer " + token}
        for offset in range(1700, 28800, 1700):
            clock.now = started + offset
            assert client.get("/api/projects", headers=headers).status_code == 200
        clock.now = started + 28799
        assert client.get("/api/projects", headers=headers).status_code == 200
        clock.now = started + 28800
        assert client.get("/api/projects", headers=headers).status_code == 401


def test_owner_login_backoff_doubles_and_caps_without_sleep(tmp_path, monkeypatch):
    clock = SimpleNamespace(now=5000.0)
    monkeypatch.setattr(owner_access, "time", SimpleNamespace(monotonic=lambda: clock.now))
    password = "Disposable login throttle passphrase"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        for delay in (2, 4, 8, 16, 30, 30):
            rejected = client.post("/api/auth/login", json={"password": "incorrect fixture password"})
            assert rejected.status_code == 401
            assert client.post("/api/auth/login", json={"password": password}).status_code == 429
            clock.now += delay - 0.1
            assert client.post("/api/auth/login", json={"password": password}).status_code == 429
            clock.now += 0.1
        assert client.post("/api/auth/login", json={"password": password}).status_code == 200


def test_vault_requires_passphrase_and_rejects_tampering(tmp_path):
    path = tmp_path / "credential-vault.json"
    passphrase = "Long fixture vault passphrase"
    values = {"INDUS_INTEGRATION_FIXTURE": "sensitive-fixture-value"}
    save_vault(path, passphrase, values)
    payload = path.read_text()
    assert passphrase not in payload and all(value not in payload for value in values.values())
    assert open_vault(path, passphrase) == values
    with pytest.raises(ValueError, match="wrong"):
        open_vault(path, "wrong")
    record = json.loads(payload)
    record["data"] = ("10" if not record["data"].startswith("10") else "20") + record["data"][2:]
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="invalid"):
        open_vault(path, passphrase)


def test_tool_approval_is_bound_to_session_and_can_be_discarded(tmp_path, monkeypatch):
    password = "Fixture only approval password"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    config = tmp_path / "config"
    config.mkdir()
    (config / "tool-policy.json").write_text(json.dumps({
        "enabled": True, "projects": {"local": ["files.list"], "other": ["files.list"]},
    }))
    path = "/api/tools/local"
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        def sign_in():
            token = client.post("/api/auth/login", json={"password": password}).json()["token"]
            return {"Authorization": "Bearer " + token}

        def propose(headers):
            result = client.post(path + "/propose", json={"action": "files.list"}, headers=headers)
            assert result.status_code == 200, result.text
            return {"token": result.json()["token"]}

        first_session = sign_in()
        first = propose(first_session)
        listed = client.get(path + "/pending", headers=first_session)
        assert listed.headers["cache-control"] == "no-store"
        assert [item["token"] for item in listed.json()["items"]] == [first["token"]]
        assert client.get("/api/tools/other/pending", headers=first_session).json()["items"] == []
        active_session = sign_in()
        assert client.get(path + "/pending", headers=first_session).status_code == 401
        assert client.get(path + "/pending", headers=active_session).json()["items"] == []
        assert client.get(path + "/history", headers=first_session).status_code == 401
        assert client.get(path + "/history", headers=active_session).status_code == 200
        assert client.post(path + "/execute", json=first, headers=first_session).status_code == 401
        assert client.post(path + "/execute", json=first, headers=active_session).status_code == 403
        blocked = client.post(path + "/propose", json={"action": "files.list"},
                              headers={**active_session, "Sec-Fetch-Site": "cross-site"})
        assert blocked.status_code == 403
        pending = propose(active_session)
        assert client.post(path + "/discard", json=pending, headers=active_session).status_code == 204
        assert client.get(path + "/pending", headers=active_session).json()["items"] == []
        assert client.post(path + "/execute", json=pending, headers=active_session).status_code == 403
        assert client.post(path + "/execute", json=propose(active_session), headers=active_session).status_code == 200
        assert client.get(path + "/pending", headers=active_session).json()["items"] == []
        monkeypatch.setattr("indus.tool_broker.APPROVAL_SECONDS", 0)
        expired = propose(active_session)
        assert client.get(path + "/pending", headers=active_session).json()["items"] == []
        assert client.post(path + "/execute", json=expired, headers=active_session).status_code == 403
