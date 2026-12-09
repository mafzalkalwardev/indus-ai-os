import json
import time

from fastapi.testclient import TestClient

from indus.goals import GoalEngine, GoalSpec
from indus.main import create_app
from indus.memory import MemoryStore
from indus.owner_access import configure_owner
from indus.tasks import TaskQueue


def test_project_access_controls_routes_discovery_and_restarted_workers(tmp_path, monkeypatch):
    data = tmp_path / "runtime-data"
    store = MemoryStore(data / "memory.sqlite3")
    queue = TaskQueue(store, data, 2)
    goals = GoalEngine(store, queue.registry, 2)
    options = {"base_url": "http://127.0.0.1:8765"}
    client = TestClient(create_app(tmp_path), **options)
    now = int(time.time())
    records = {}
    for project in ("private", "shared"):
        assert client.put(f"/api/projects/{project}", json={"name": project}).status_code == 200
        job = queue.submit(project, "memory-report", "queued")
        queue.transition(project, job["id"], "queued")
        schedule = queue.schedule(project, "memory-report", 60, now - 120)
        goal = goals.submit(project, GoalSpec.model_validate({
            "objective": "Review project memory", "criteria": ["Inspect evidence"],
            "capabilities": ["memory"], "steps": [{"id": "notes", "capability": "memory"}],
        }))
        goals.transition(project, goal["id"], "approve", goal["revision"])
        records[project] = (job["id"], schedule["next_at"], goal["id"])

    config = tmp_path / "config" / "runtime-defaults.json"
    config.parent.mkdir()
    config.write_text(json.dumps({"allowed_projects": ["shared", "new"]}), encoding="utf-8")
    password = "fixture-only project access passphrase"
    monkeypatch.setattr("getpass.getpass", lambda _: password)
    configure_owner(data)
    with TestClient(create_app(tmp_path), **options) as restricted:
        assert restricted.get("/api/projects").status_code == 401
        assert restricted.get("/api/projects/shared/approvals").status_code == 401
        login = restricted.post("/api/auth/login", json={"password": password})
        assert login.status_code == 200
        restricted.headers["Authorization"] = "Bearer " + login.json()["token"]
        assert [item["id"] for item in restricted.get("/api/projects").json()] == ["new", "shared"]
        assert restricted.put("/api/projects/private", json={"name": "renamed"}).status_code == 403
        for suffix in ("business", "context", "conversations", "developer", "goals",
                       "knowledge", "schedules", "tasks"):
            assert restricted.get(f"/api/projects/private/{suffix}").status_code == 403
        assert restricted.get("/api/tools/private").status_code == 403
        assert restricted.get("/api/projects/private/approvals").status_code == 403
        assert restricted.post("/api/projects/private/conversations", json={"title": "Denied"}).status_code == 403
        assert restricted.get("/api/projects/shared/conversations").status_code == 200
        assert restricted.put("/api/projects/new", json={"name": "New project"}).status_code == 200

        shared_job, _, shared_goal = records["shared"]
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if (queue.get("shared", shared_job)["status"] == "completed"
                    and goals.inspect("shared", shared_goal)["state"] == "VERIFYING"):
                break
            time.sleep(.05)
        assert queue.get("shared", shared_job)["status"] == "completed"
        assert goals.inspect("shared", shared_goal)["state"] == "VERIFYING"
        assert queue.schedules("shared")[0]["next_at"] > now

    private_job, private_schedule, private_goal = records["private"]
    assert queue.get("private", private_job)["status"] == "queued"
    assert len(queue.list("private")) == 1
    assert queue.schedules("private")[0]["next_at"] == private_schedule
    assert goals.inspect("private", private_goal)["state"] == "PENDING"


def test_approval_inbox_lists_only_pending_requests_in_the_selected_project(tmp_path, monkeypatch):
    password = "disposable approvals test passphrase"
    monkeypatch.setattr("getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    token = client.post("/api/auth/login", json={"password": password}).json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    project = "/api/projects/local"
    task = client.post(project + "/tasks", json={"recipe": "memory-report", "key": "review"}).json()
    client.post("/api/projects/other/tasks", json={"recipe": "host-report", "key": "review"})
    invoice = client.post(project + "/business", json={
        "key": "invoice", "operation": {"kind": "invoice.draft", "customer": "Fixture",
                                       "currency": "USD", "items": [
                                           {"description": "Service", "quantity": 1, "unit_minor": 100},
                                       ]},
    })
    assert invoice.status_code == 201
    invoice_id = invoice.json()["id"]
    assert client.get(project + "/approvals").json() == {
        "items": [{"kind": "business", "id": invoice_id, "title": "invoice.draft"},
                  {"kind": "task", "id": task["id"], "title": "memory-report"}],
        "has_more": False,
    }
    assert client.get(project + "/business/" + invoice_id).status_code == 200
    assert client.get("/api/projects/other/business/" + invoice_id).status_code == 404
    assert client.post(project + "/business/" + invoice_id + "/approve").status_code == 200
    assert client.post(project + "/tasks/" + task["id"] + "/cancel").status_code == 200
    assert client.get(project + "/approvals").json()["items"] == []


def test_project_discovery_includes_every_scoped_store(tmp_path):
    store = MemoryStore(tmp_path / "runtime-data" / "memory.sqlite3")
    with store.connect(write=True) as db:
        db.execute("INSERT INTO schedules VALUES ('schedule', 'schedule-only', 'host-report', 60, 1, 1)")
        db.execute("INSERT INTO goals (id,project,specification,state,priority) VALUES "
                   "('goal','goal-only','{}','WAITING_FOR_APPROVAL',0)")
        db.execute("INSERT INTO integrations "
                   "(id,project,request_key,account,kind,payload,status) "
                   "VALUES ('business','business-only','fixture','','invoice.draft','{}','proposal')")
        db.execute("INSERT INTO developer_workspaces (id,project,name,editable) "
                   "VALUES ('workspace','workspace-only','Fixture','[]')")
        db.execute("INSERT INTO context_notes "
                   "(id,project,kind,body,fingerprint,created_at) "
                   "VALUES ('note','context-only','project','Fixture','fingerprint',1)")
        db.execute("INSERT INTO jobs (id,project,recipe,request_key,status,available_at) "
                   "VALUES ('job','task-only','host-report','fixture','approval',1)")

    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    projects = client.get("/api/projects").json()
    assert {item["id"] for item in projects} == {
        "local", "context-only", "business-only", "goal-only", "schedule-only", "task-only", "workspace-only",
    }
