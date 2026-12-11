import time

from fastapi.testclient import TestClient
import pytest

from indus.main import create_app
from indus.memory import MemoryStore
from indus.tasks import RECIPES, TaskQueue, TaskConflict


def test_worker_approval_duplicate_and_project_isolation(tmp_path):
    base = "/api/projects/local/tasks"
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        client.post("/api/projects/local/conversations", json={"title": "Visible title"})
        client.post("/api/projects/other/conversations", json={"title": "Hidden title"})
        request = {"recipe": "memory-report", "key": "repeat"}
        result = client.post(base, json=request)
        assert result.status_code == 201
        job = result.json()
        assert job["status"] == "approval"
        assert client.post(base, json=request).json()["id"] == job["id"]
        assert client.post(base, json={**request, "recipe": "host-report"}).status_code == 409
        url = base + "/" + job["id"]
        assert client.get(url.replace("/local/", "/other/")).status_code == 404
        assert client.get(url).json()["results"] == {}
        assert client.post(url + "/approve").status_code == 200
        limit = time.monotonic() + 5
        while time.monotonic() < limit:
            completed = client.get(url).json()
            if completed["status"] == "completed":
                break
            time.sleep(.05)
        assert completed["status"] == "completed"
        assert completed["results"]["report"]["memory"]["recent_conversations"][0]["title"] == "Visible title"
        assert "Hidden title" not in str(completed)
        assert [event["event"] for event in completed["events"]].count("checkpoint") == 2
        assert client.post(url + "/cancel").status_code == 409


def test_recovery_reuses_checkpoint_and_bounds_retries(tmp_path):
    store = MemoryStore(tmp_path / "memory.sqlite3")
    queue = TaskQueue(store, tmp_path, retries=1)
    job = queue.submit("local", "workspace-report", "once")
    queue.transition("local", job["id"], "queued")
    now = int(time.time())
    first = queue.claim(now)
    queue.checkpoint(first, "hardware", {"data": "persisted"}, now)
    interrupted = queue.claim(now)
    assert RECIPES[interrupted["recipe"]][interrupted["step"]] == "memory"
    recovered = TaskQueue(MemoryStore(store.path), tmp_path, retries=1)
    recovered.recover()
    claim = recovered.claim(now)
    assert claim["step"] == 1 and claim["results"]["hardware"]["data"] == "persisted"
    recovered.checkpoint(claim, "memory", None, now, "FixtureError")
    assert recovered.get("local", job["id"])["status"] == "failed"


def test_schedule_coalesces_missed_occurrences_and_cancellation(tmp_path, monkeypatch):
    queue = TaskQueue(MemoryStore(tmp_path / "memory.sqlite3"), tmp_path, retries=1)
    now = int(time.time())
    schedule = queue.schedule("local", "host-report", 60, now - 1600)
    monkeypatch.setattr("indus.tasks.time.time", lambda: now + 1)
    claimed = queue.claim(now)
    assert claimed["request_key"].startswith("schedule:" + schedule["id"])
    assert queue.claim(now) is None
    queue.transition("local", claimed["id"], "cancelled")
    queue.checkpoint(claimed, "hardware", {"discard": True}, now)
    assert queue.get("local", claimed["id"])["results"] == {}
    assert queue.schedules("local")[0]["next_at"] == now + 60
    queue.disable_schedule("local", schedule["id"])
    assert queue.claim(now + 120) is None
    with pytest.raises(TaskConflict):
        queue.transition("local", claimed["id"], "queued")


def test_retry_is_delayed_and_bounded(tmp_path):
    queue = TaskQueue(MemoryStore(tmp_path / "memory.sqlite3"), tmp_path, retries=1)
    job = queue.submit("local", "host-report", "retry")
    queue.transition("local", job["id"], "queued")
    now = int(time.time())
    first = queue.claim(now)
    queue.checkpoint(first, "hardware", None, now, "FixtureError")
    assert queue.claim(now) is None
    second = queue.claim(now + 2)
    queue.checkpoint(second, "hardware", None, now + 2, "FixtureError")
    assert queue.get("local", job["id"])["status"] == "failed"


def test_runtime_worker_executes_approved_schedule_after_restart(tmp_path):
    url = "/api/projects/local/schedules"
    client_options = {"base_url": "http://127.0.0.1:8765"}
    with TestClient(create_app(tmp_path), **client_options) as client:
        request = {"recipe": "memory-report", "interval_seconds": 60}
        assert client.post(url, json=request).status_code == 422
        scheduled = client.post(url, json={**request, "approved": True})
        assert scheduled.status_code == 201
    store = MemoryStore(tmp_path / "runtime-data" / "memory.sqlite3")
    with store.connect(write=True) as db:
        db.execute("UPDATE schedules SET next_at = ?", (int(time.time()) - 1,))
    with TestClient(create_app(tmp_path), **client_options) as client:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            jobs = client.get("/api/projects/local/tasks").json()
            if jobs and jobs[0]["status"] == "completed":
                break
            time.sleep(.05)
        assert len(jobs) == 1 and jobs[0]["status"] == "completed"
        assert client.delete(url + "/" + scheduled.json()["id"]).status_code == 204
