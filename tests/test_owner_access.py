import json

from fastapi.testclient import TestClient
import pytest

from indus.main import create_app
from indus.owner_access import configure_owner
from indus.vault import open_vault, save_vault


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
