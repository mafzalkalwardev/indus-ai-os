import sqlite3

from fastapi.testclient import TestClient
import pytest

from indus.inference import InferenceError
from indus.main import create_app
from indus.memory import MIGRATIONS, MemoryStore

BASE = "/api/projects/island/conversations"


def client_for(home, factory=None):
    options = {"manager_factory": factory} if factory else {}
    return TestClient(create_app(home, **options), base_url="http://127.0.0.1:8765")


def test_migrations_and_future_schema(tmp_path):
    path = tmp_path / "memory.sqlite3"
    with sqlite3.connect(path) as db:
        for statement in MIGRATIONS[0]:
            db.execute(statement)
        db.execute("PRAGMA user_version = 1")
        db.execute("INSERT INTO conversations (id, project, title) VALUES ('existing', 'island', 'Existing')")
    assert MemoryStore(path).get("island", "existing")["title"] == "Existing"
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (len(MIGRATIONS),)
        db.execute(f"PRAGMA user_version = {len(MIGRATIONS) + 1}")
    with pytest.raises(ValueError, match="newer"):
        MemoryStore(path)


def test_crud_stream_search_export_restart_and_isolation(tmp_path):
    observed = []

    class FixtureModel:
        async def stream(self, prompt, max_tokens, *, model_id, chat):
            observed.append((prompt, model_id))
            yield "First "
            yield "answer"

    config = tmp_path / "config"
    config.mkdir()
    (config / "models.json").write_text(
        '{"models":[{"id":"local","artifact":"test.gguf","endpoint":"http://127.0.0.1:8080",'
        '"context_tokens":512,"kv_bytes_per_token":8,"runtime_overhead_bytes":268435456}]}'
    )
    client = client_for(tmp_path, lambda *_: FixtureModel())
    created = client.post(BASE, json={"title": "Notes"})
    assert created.status_code == 201
    path = BASE + "/" + created.json()["id"]
    assert client.put(path, json={"title": "Renamed", "model": "missing"}).status_code == 422
    assert client.put(path, json={"title": "Renamed", "model": "local"}).json()["model"] == "local"
    other = path.replace("/island/", "/other/")
    assert client.get(other + "/export").status_code == 404
    assert client.delete(other).status_code == 404
    assert client.post(other + "/stream", json={"message": "Hello"}).status_code == 404
    for message in ("Needle", "Follow up"):
        response = client.post(path + "/stream", json={"message": message})
        assert response.text.count("event: delta") == 2
        assert response.text.endswith("event: done\ndata: {}\n\n")
    assert observed == [
        ("User: Needle\nAssistant:", "local"),
        ("User: Needle\nAssistant: First answer\nUser: Follow up\nAssistant:", "local"),
    ]
    restarted = client_for(tmp_path)
    assert len(restarted.get(BASE, params={"q": "needle"}).json()) == 1
    assert restarted.get(BASE.replace("/island/", "/other/")).json() == []
    export = restarted.get(path + "/export")
    assert "attachment" in export.headers["Content-Disposition"]
    assert export.json() == restarted.get(path).json()
    assert len(export.json()["messages"]) == 4
    assert restarted.get(path, params={"after": export.json()["messages"][0]["id"]}).json()["messages"] == (
        export.json()["messages"][1:]
    )
    assert restarted.delete(path).status_code == 204
    assert restarted.get(path).status_code == 404
    with sqlite3.connect(tmp_path / "runtime-data" / "memory.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM messages").fetchone() == (0,)


def test_partial_completion_and_preflight_guard(tmp_path):
    class BrokenModel:
        async def stream(self, *args, **kwargs):
            yield "partial"
            raise InferenceError("Fixture disconnected")

    client = client_for(tmp_path, lambda *_: BrokenModel())
    path = BASE + "/" + client.post(BASE, json={"title": "Failure"}).json()["id"]
    assert client.post(path + "/stream", json={"message": " "}).status_code == 422
    assert client.post(path + "/stream", json={"message": "x" * 65536}).status_code == 422
    response = client.post(path + "/stream", json={"message": "Hello"})
    assert "event: error" in response.text and "event: done" not in response.text
    assert [row["role"] for row in client.get(path).json()["messages"]] == ["user"]


def test_loopback_host_and_origin(tmp_path):
    client = client_for(tmp_path)
    assert client.get("/health", headers={"Host": "external.test"}).status_code == 400
    assert client.post(BASE, json={"title": "Denied"}, headers={"Origin": "https://external.test"}).status_code == 403
    assert client.get(BASE).json() == []
    assert client.post(
        BASE, json={"title": "Allowed"}, headers={"Origin": "http://127.0.0.1:8765"}
    ).status_code == 201


def test_large_export_preserves_every_message(tmp_path):
    client = client_for(tmp_path)
    item = client.post(BASE, json={"title": "Larger conversation"}).json()
    store = MemoryStore(tmp_path / "runtime-data" / "memory.sqlite3")
    body = "Καλημέρα " * 5500
    for _ in range(11):
        store.append("island", item["id"], "user", body)
    response = client.get(BASE + "/" + item["id"] + "/export")
    assert response.status_code == 200
    assert response.json()["messages"][-1]["content"] == body
    assert len(response.json()["messages"]) == 11
