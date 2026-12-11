import time

from fastapi.testclient import TestClient

from indus.main import create_app
from indus.owner_access import configure_owner


def test_model_proposal_is_scoped_and_requires_explicit_approval(tmp_path, monkeypatch):
    base = "http://127.0.0.1:8765"
    fixture_password = "Owner fixture passphrase"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: fixture_password)
    configure_owner(tmp_path / "runtime-data")
    responses = iter(['{"recipe":"run-shell"}', '{"recipe":"memory-report"}'])

    class FixturePlanner:
        async def stream(self, prompt, max_tokens, **options):
            assert "Goal: " in prompt and max_tokens == 48
            assert options["require_chat_template"]
            yield next(responses)

    endpoint = "/api/projects/local/tasks"
    with TestClient(create_app(tmp_path, manager_factory=lambda *_: FixturePlanner()), base_url=base) as client:
        request = {"goal": "Summarize my local conversations", "key": "planner-test"}
        assert client.post(endpoint + "/plan", json=request).status_code == 401
        token = client.post("/api/auth/login", json={"password": fixture_password}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        assert client.post(endpoint + "/plan", json=request).status_code == 422
        assert client.get(endpoint).json() == []
        proposed = client.post(endpoint + "/plan", json=request)
        assert proposed.status_code == 201
        assert proposed.json()["recipe"] == "memory-report"
        job = endpoint + "/" + proposed.json()["id"]
        assert client.get(job.replace("/local/", "/other/")).status_code == 404
        assert client.get(job).json()["status"] == "approval"
        assert client.post(job + "/approve").status_code == 200
        until = time.monotonic() + 5
        while time.monotonic() < until:
            observed = client.get(job).json()
            if observed["status"] == "completed":
                break
            time.sleep(.05)
        assert observed["status"] == "completed"
        assert "memory" in observed["results"]["report"]
