import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import json
import threading

from fastapi.testclient import TestClient
import httpx

from indus.config import RuntimeConfig
from indus.integrations import IntegrationLedger
from indus.main import create_app
from indus.memory import MemoryStore
from indus.owner_access import configure_owner
from indus.vault import open_vault, save_vault

BASE = "/api/projects/local/business"


def client_for(home, config=None, transport=None):
    return TestClient(create_app(home, config, integration_transport=transport), base_url="http://127.0.0.1:8765")


def proposal(client, kind, key, account="", **fields):
    response = client.post(BASE, json={"key": key, "account": account, "operation": {"kind": kind, **fields}})
    assert response.status_code == 201, response.text
    return BASE + "/" + response.json()["id"]


def test_invoice_is_local_idempotent_and_scoped(tmp_path):
    client = client_for(tmp_path)
    fields = {"customer": "Sample customer", "currency": "USD",
              "items": [{"description": "Consultation", "quantity": 2, "unit_minor": 1800}]}
    path = proposal(client, "invoice.draft", "draft", **fields)
    assert proposal(client, "invoice.draft", "draft", **fields) == path
    assert client.post(path + "/execute").status_code == 409
    assert client.post(path.replace("/local/", "/unrelated/") + "/approve").status_code == 404
    assert client.post(path + "/approve").status_code == 200
    result = client.post(path + "/execute").json()
    assert result["result"]["total_minor"] == 3600
    assert result["result"]["status"] == "draft"
    assert client_for(tmp_path).post(path + "/execute").json() == result
    assert client.get(BASE + "/report").json() == [{"kind": "invoice.draft", "status": "completed", "count": 1}]


def test_all_external_adapters_use_fixture_and_require_permission(tmp_path, monkeypatch):
    routes = {
        "gmail": ("gmail", ""), "calendar": ("google-calendar", "primary"),
        "social": ("mastodon", "https://mastodon.example"), "crm": ("hubspot", ""),
        "repo": ("github", "owner/private-test"),
    }
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    db = config_dir / "integration-policy.json"
    db.write_text(json.dumps({
        name: {"kind": kind, "target": target, "projects": ["local"],
               "credential_env": "INDUS_INTEGRATION_TEST"}
        for name, (kind, target) in routes.items()
    }))
    monkeypatch.setenv("INDUS_INTEGRATION_TEST", "fixture-value")
    calls = []

    def record(request):
        assert request.headers["Authorization"] == "Bearer fixture-value"
        calls.append((request.url, json.loads(request.content), request.headers))
        return httpx.Response(200, json={"id": f"fixture-{len(calls)}", "private": "discarded field"})

    transport = httpx.MockTransport(record)
    disabled = client_for(tmp_path, transport=transport)
    choice = {"recipient": "fixture@example.invalid", "subject": "Sample", "text": "Fixture content"}
    path = proposal(disabled, "email.send", "mail", "gmail", **choice)
    assert disabled.post(path + "/approve").status_code == 200
    assert disabled.post(path + "/execute").status_code == 403
    assert not calls
    config = RuntimeConfig(network_tools_enabled=True, external_publish_enabled=True)
    client = client_for(tmp_path, config, transport)
    first = client.post(path + "/execute").json()
    assert first["result"] == {"provider_id": "fixture-1"}
    assert client.post(path + "/execute").json() == first
    assert len(calls) == 1
    assert b"To: fixture@example.invalid" in base64.urlsafe_b64decode(calls[0][1]["raw"])
    when = datetime.now(UTC) + timedelta(minutes=45)
    records = [
        ("calendar.create", "calendar", {"title": "Test", "start": when.isoformat(),
                                         "end": (when + timedelta(minutes=30)).isoformat()}),
        ("social.publish", "social", {"text": "Fixture", "scheduled_at": when.isoformat(),
                                      "in_reply_to_id": "103254193998341330"}),
        ("crm.create_contact", "crm", {"email": "fixture@example.invalid", "first_name": "Example"}),
        ("projects.create_issue", "repo", {"title": "Fixture issue"}),
    ]
    for kind, account, fields in records:
        path = proposal(client, kind, account, account, **fields)
        assert client.post(path + "/approve").status_code == 200
        response = client.post(path + "/execute")
        assert response.json()["status"] == "completed", response.text
    assert [call[0].host for call in calls] == [
        "gmail.googleapis.com", "www.googleapis.com", "mastodon.example", "api.hubapi.com", "api.github.com",
    ]
    assert calls[2][1]["scheduled_at"] == when.isoformat()
    assert calls[2][1]["in_reply_to_id"] == "103254193998341330"
    assert calls[2][2]["Idempotency-Key"] and calls[2][1]["visibility"] == "private"


def test_github_issue_listing_is_project_scoped_read_only_and_sanitized(tmp_path, monkeypatch):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "integration-policy.json").write_text(json.dumps({
        "repo": {"kind": "github", "target": "mafzalkalwardev/indus-ai-os",
                 "projects": ["local"], "credential_env": "INDUS_INTEGRATION_TEST"},
    }))
    monkeypatch.setenv("INDUS_INTEGRATION_TEST", "fixture-value")
    requests = []

    def record(request):
        requests.append(request)
        assert request.method == "GET"
        assert request.headers["Authorization"] == "Bearer fixture-value"
        return httpx.Response(200, json=[
            {"number": 17, "title": "Scoped issue", "state": "open",
             "html_url": "https://github.com/mafzalkalwardev/indus-ai-os/issues/17",
             "body": "private provider field", "user": {"login": "example"}},
            {"number": 18, "title": "Pull request", "state": "open",
             "html_url": "https://github.com/mafzalkalwardev/indus-ai-os/issues/18",
             "pull_request": {"url": "private"}},
        ])

    config = RuntimeConfig(network_tools_enabled=True, external_publish_enabled=False)
    client = client_for(tmp_path, config, httpx.MockTransport(record))
    path = proposal(client, "projects.list_issues", "list", "repo", state="all", per_page=2)
    assert client.post(path + "/approve").status_code == 200
    result = client.post(path + "/execute")

    assert result.status_code == 200, result.text
    assert result.json()["status"] == "completed"
    assert result.json()["result"] == {"issues": [{"number": 17, "title": "Scoped issue", "state": "open",
                                                       "url": "https://github.com/mafzalkalwardev/indus-ai-os/issues/17"}],
                                        "count": 1}
    assert str(requests[0].url) == "https://api.github.com/repos/mafzalkalwardev/indus-ai-os/issues?state=all&per_page=2"
    assert requests[0].content == b""


def test_github_issue_listing_rejects_response_from_another_repository(tmp_path, monkeypatch):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "integration-policy.json").write_text(json.dumps({
        "repo": {"kind": "github", "target": "mafzalkalwardev/indus-ai-os",
                 "projects": ["local"], "credential_env": "INDUS_INTEGRATION_TEST"},
    }))
    monkeypatch.setenv("INDUS_INTEGRATION_TEST", "fixture-value")
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=[
        {"number": 17, "title": "Foreign", "state": "open",
         "html_url": "https://github.com/other/private/issues/17"},
    ]))
    config = RuntimeConfig(network_tools_enabled=True, external_publish_enabled=False)
    client = client_for(tmp_path, config, transport)
    path = proposal(client, "projects.list_issues", "list", "repo")
    assert client.post(path + "/approve").status_code == 200
    result = client.post(path + "/execute")
    assert result.status_code == 200
    assert result.json()["status"] == "uncertain"
    assert result.json()["result"] is None


def test_interrupted_send_is_uncertain_and_never_replayed(tmp_path):
    args = {"recipient": "fixture@example.invalid", "subject": "Example", "text": "Fixture"}
    path = proposal(client_for(tmp_path), "email.send", "one", "gmail", **args)
    identifier = path.rsplit("/", 1)[-1]
    store = MemoryStore(tmp_path / "runtime-data" / "memory.sqlite3")
    with store.connect(write=True) as db:
        db.execute("UPDATE integrations SET status = 'sending' WHERE id = ?", (identifier,))
    restarted = client_for(tmp_path)
    assert restarted.get(BASE).json()[0]["status"] == "uncertain"
    assert restarted.post(path + "/execute").status_code == 409


def test_vault_lock_between_claim_and_dispatch(tmp_path, monkeypatch):
    data = tmp_path / "runtime-data"
    password = "Fixture only owner password"
    secret_name = "INDUS_INTEGRATION_FIXTURE"
    vault_path = data / "credential-vault.json"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(data)
    save_vault(vault_path, "Fixture only vault passphrase", {secret_name: "vault-fixture-value"})
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "integration-policy.json").write_text(json.dumps({
        "mail": {"kind": "gmail", "target": "", "projects": ["local"], "credential_env": secret_name},
    }))
    monkeypatch.setenv(secret_name, "environment-must-not-be-used")
    dispatched = []

    def provider(request):
        dispatched.append(request.headers["Authorization"])
        return httpx.Response(200, json={"id": "fixture-receipt"})

    config = RuntimeConfig(network_tools_enabled=True, external_publish_enabled=True)
    app = create_app(tmp_path, config, integration_transport=httpx.MockTransport(provider),
                     credentials=open_vault(vault_path, "Fixture only vault passphrase"))
    base_url = "http://127.0.0.1:8765"
    lock = "/api/security/vault/lock"
    with TestClient(app, base_url=base_url) as client:
        assert client.post(lock).status_code == 401
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        assert client.get("/api/security/vault").json() == {"configured": True, "unlocked": True}
        fields = {"recipient": "fixture@example.invalid", "subject": "Example", "text": "Fixture"}
        first = proposal(client, "email.send", "first", "mail", **fields)
        assert client.post(first + "/approve").status_code == 200
        assert client.post(first + "/execute").json()["status"] == "completed"
        second = proposal(client, "email.send", "second", "mail", **fields)
        assert client.post(second + "/approve").status_code == 200

        claimed, released = threading.Event(), threading.Event()
        transition = IntegrationLedger.transition

        def claim_then_wait(self, project, identifier, before, after, result=None):
            changed = transition(self, project, identifier, before, after, result)
            if after == "sending":
                claimed.set()
                assert released.wait(5)
            return changed

        monkeypatch.setattr(IntegrationLedger, "transition", claim_then_wait)
        with ThreadPoolExecutor(max_workers=1) as executor:
            request = executor.submit(client.post, second + "/execute")
            try:
                assert claimed.wait(5)
                assert client.post(lock).status_code == 204
            finally:
                released.set()
            assert request.result(timeout=5).status_code == 403
        assert client.get("/api/security/vault").json() == {"configured": True, "unlocked": False}
        assert client.post(second + "/execute").status_code == 403
        assert any(row["id"] == second.rsplit("/", 1)[-1] and row["status"] == "approved"
                   for row in client.get(BASE).json())
        assert dispatched == ["Bearer vault-fixture-value"]
