import asyncio
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
import sys
from zipfile import ZipFile

from fastapi.testclient import TestClient
import pytest

from indus.main import create_app
from indus.tool_broker import ACTIONS, AUDIT_WINDOW, ToolBroker
from indus.tool_providers import COMMANDS, ToolDenied, ToolInput

BASE = "/api/tools/local"


def owner_policy(home, **options):
    config = home / "config"
    config.mkdir(exist_ok=True)
    (config / "tool-policy.json").write_text(json.dumps({
        "enabled": True, "projects": {"local": sorted(ACTIONS)}, **options,
    }))


def test_scoped_files_terminal_approval_and_audit(tmp_path):
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    assert client.get(BASE).json()["actions"] == []
    assert client.post(BASE + "/propose", json={"action": "files.list"}).status_code == 403
    owner_policy(tmp_path)

    def propose(action, **data):
        response = client.post(BASE + "/propose", json={"action": action, **data})
        assert response.status_code == 200, response.text
        return response.json()["token"]

    def execute(token, project=BASE):
        return client.post(project + "/execute", json={"token": token})

    token = propose("files.write", path="note.txt", content="Private fixture\nTwo")
    assert execute(token, "/api/tools/other").status_code == 403
    assert execute(token).json()["bytes"] == 19
    assert execute(token).status_code == 403
    assert execute(propose("terminal.lines", path="note.txt")).json() == {"stdout": "2"}
    assert execute(propose("files.read", path="note.txt")).json()["text"] == "Private fixture\nTwo"
    for name in ("../outside.txt", "C:/outside", "sub//file", "nul.txt", "link\\name"):
        assert client.post(BASE + "/propose", json={"action": "files.read", "path": name}).status_code == 403
    managed = tmp_path / "runtime-data" / "workspaces" / "local"
    outside = tmp_path / "private.txt"
    outside.write_text("outside")
    os.link(outside, managed / "linked.txt")
    assert execute(propose("files.read", path="linked.txt")).status_code == 403
    assert client.post(BASE + "/propose", json={"action": "browser.inspect",
                       "url": "https://example.invalid/"}).status_code == 403

    pending = propose("files.list")
    assert client.post("/api/tools/stop/all").status_code == 204
    assert execute(pending).status_code == 403
    assert client.get(BASE).json() == {"actions": [], "stopped": True}
    audit = (tmp_path / "runtime-data" / "tool-audit.jsonl").read_text()
    assert "Private fixture" not in audit and "note.txt" not in audit
    assert '"result": "succeeded"' in audit and '"result": "denied"' in audit


def test_workspace_directory_spelling_respects_project_id(tmp_path):
    owner_policy(tmp_path, projects={"local": ["files.read"], "LOCAL": ["files.read"]})
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    storage = tmp_path / "runtime-data" / "workspaces"
    root = storage / "local"
    root.mkdir(parents=True)
    name = "fixture.txt"
    (root / name).write_text("Scoped fixture", encoding="utf-8")

    def read(project):
        endpoint = f"/api/tools/{project}"
        proposal = client.post(endpoint + "/propose", json={"action": "files.read", "path": name})
        assert proposal.status_code == 200
        return client.post(endpoint + "/execute", json={"token": proposal.json()["token"]})

    assert read("local").json()["text"] == "Scoped fixture"
    aliases_existing = (storage / "LOCAL").exists()
    wrong_project = read("LOCAL")
    if aliases_existing:
        assert wrong_project.status_code == 403
        assert wrong_project.json()["detail"] == "Workspace directory name does not match the project ID"
    else:
        assert wrong_project.status_code == 422
        (storage / "LOCAL" / name).write_text("Separate fixture", encoding="utf-8")
        assert read("LOCAL").json()["text"] == "Separate fixture"


def test_revalidate_policy_and_cancel_running_command(tmp_path, monkeypatch):
    owner_policy(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    broker = ToolBroker(tmp_path, data)
    request = ToolInput(action="files.list")
    token, _ = broker.prepare("local", request)
    (tmp_path / "config" / "tool-policy.json").unlink()

    async def run():
        with pytest.raises(ToolDenied, match="no longer permitted"):
            await broker.execute("local", token)
        owner_policy(tmp_path)
        write = ToolInput(action="files.write", path="text.txt", content="one")
        await broker.execute("local", broker.prepare("local", write)[0])
        monkeypatch.setitem(COMMANDS, "terminal.lines", "import time; time.sleep(20)")
        command = ToolInput(action="terminal.lines", path="text.txt")
        with pytest.raises(ToolDenied, match="timed out"):
            await broker.execute("local", broker.prepare("local", command)[0])
        pending = asyncio.create_task(broker.execute("local", broker.prepare("local", command)[0]))
        while broker.running is None:
            await asyncio.sleep(.01)
        await asyncio.sleep(.08)
        broker.stop()
        with pytest.raises(ToolDenied, match="stopped"):
            await pending
        assert broker.running is None

    asyncio.run(run())


def test_provider_previews_and_scoped_document(tmp_path, monkeypatch):
    owner_policy(tmp_path)
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    workspace = tmp_path / "runtime-data" / "workspaces" / "local"
    workspace.mkdir(parents=True)
    with ZipFile(workspace / "fixture.docx", "w") as doc:
        doc.writestr("word/document.xml", (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:p><w:r><w:t>Private document fixture</w:t></w:r></w:p></w:document>"
        ))

    def propose(action, **data):
        return client.post(BASE + "/propose", json={"action": action, **data})

    def execute(proposal):
        assert proposal.status_code == 200, proposal.text
        return client.post(BASE + "/execute", json={"token": proposal.json()["token"]})

    doc = propose("document.extract", path="fixture.docx")
    assert doc.json()["preview"] == {
        "action": "document.extract", "path": "fixture.docx",
        "description": "Extract text from a workspace document.",
    }
    assert execute(doc).json() == {"text": "Private document fixture"}
    assert propose("document.extract", path="fixture.pdf").status_code == 403
    assert propose("diagnostics.resources", path="fixture.docx").status_code == 403
    assert propose("files.write", path="fixture.txt", content="é" * 131073).status_code == 403
    write = propose("files.write", path="fixture.txt", content="Test é")
    assert write.json()["preview"]["content_bytes"] == 7
    assert "Test é" not in write.text
    assert not (workspace / "fixture.txt").exists()

    probes = execute(propose("diagnostics.resources"))
    assert probes.status_code == 200, probes.text
    assert probes.json()["hardware"]["storage_free_bytes"] > 0

    opened = []
    monkeypatch.setattr("indus.tool_providers.open_workspace", lambda path: opened.append(path) or {"opened": True})
    launch = propose("desktop.open_workspace")
    assert launch.json()["preview"]["path"] == "."
    assert propose("desktop.open_workspace", path="fixture.docx").status_code == 403
    assert not opened
    assert execute(launch).json() == {"opened": True}
    assert opened == [workspace]
    audit = (tmp_path / "runtime-data" / "tool-audit.jsonl").read_text()
    assert "Private document fixture" not in audit and "fixture.docx" not in audit


def test_application_launch_is_project_allowlisted_approved_and_revalidated(tmp_path, monkeypatch):
    from indus.owner_access import configure_owner

    executable = tmp_path / "approved-editor.exe"
    replacement = tmp_path / "replacement-editor.exe"
    executable.write_bytes(b"fixture executable")
    replacement.write_bytes(b"replacement fixture")
    os.chmod(executable, 0o755)
    os.chmod(replacement, 0o755)
    owner_policy(tmp_path, applications={"local": {"editor": str(executable)}})
    password = "Disposable launcher test passphrase"
    monkeypatch.setattr("getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    calls = []
    monkeypatch.setattr("indus.tool_providers.launch_application",
                        lambda path: calls.append(path) or {"launched": True, "process_id": 42})
    endpoint = BASE + "/propose"
    request = {"action": "desktop.launch_application", "application_id": "editor"}
    assert client.post(endpoint, json=request).status_code == 401
    token = client.post("/api/auth/login", json={"password": password}).json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    proposal = client.post(endpoint, json=request)
    assert proposal.status_code == 200, proposal.text
    assert proposal.json()["preview"]["executable"] == str(executable)
    assert proposal.json()["preview"]["application_id"] == "editor"
    assert calls == []
    assert client.post(endpoint, json=request | {"path": "untrusted.exe"}).status_code == 403
    assert client.post("/api/tools/other/propose", json=request).status_code == 403
    launch = client.post(BASE + "/execute", json={"token": proposal.json()["token"]})
    assert launch.status_code == 200 and launch.json() == {"launched": True, "process_id": 42}
    assert calls == [executable]

    stale = client.post(endpoint, json=request)
    policy_path = tmp_path / "config" / "tool-policy.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    policy["applications"]["local"]["editor"] = str(replacement)
    policy_path.write_text(json.dumps(policy), encoding="utf-8")
    rejected = client.post(BASE + "/execute", json={"token": stale.json()["token"]})
    assert rejected.status_code == 403
    assert calls == [executable]


def test_application_launcher_uses_direct_shell_free_process_creation(tmp_path, monkeypatch):
    from indus.tool_providers import launch_application, subprocess

    executable = tmp_path / "approved-editor.exe"
    executable.write_bytes(b"fixture executable")
    calls = []

    class Process:
        pid = 42

    def popen(arguments, **options):
        calls.append((arguments, options))
        return Process()

    monkeypatch.setattr(subprocess, "Popen", popen)
    assert launch_application(executable) == {"launched": True, "process_id": 42}
    assert len(calls) == 1
    arguments, options = calls[0]
    assert arguments == [str(executable)]
    assert options["shell"] is False
    assert options["close_fds"] is True
    assert options["stdin"] is options["stdout"] is options["stderr"] is subprocess.DEVNULL
    if sys.platform != "win32":
        assert options["start_new_session"] is True


def test_application_allowlist_rejects_symlinked_executable(tmp_path):
    executable = tmp_path / "real-editor.exe"
    linked = tmp_path / "approved-editor.exe"
    executable.write_bytes(b"fixture executable")
    try:
        linked.symlink_to(executable)
    except OSError:
        pytest.skip("Creating symlinks is unavailable on this host")
    owner_policy(tmp_path, applications={"local": {"editor": str(linked)}})
    runtime_data = tmp_path / "runtime-data"
    runtime_data.mkdir()
    broker = ToolBroker(tmp_path, runtime_data)
    with pytest.raises(ToolDenied, match="links or reparse"):
        broker.prepare("local", ToolInput(action="desktop.launch_application", application_id="editor"),
                       session=b"fixture session")


def test_native_text_entry_is_owner_approved_exact_and_audited(tmp_path, monkeypatch):
    from dataclasses import replace
    from indus.owner_access import configure_owner
    from indus.tool_providers import TOOLS

    owner_policy(tmp_path, projects={"local": ["desktop.set_text"]},
                 desktop_windows={"local": ["Approved editor"]})
    monkeypatch.setitem(TOOLS, "desktop.set_text", replace(TOOLS["desktop.set_text"], platform=None))
    password = "Disposable native text fixture"
    monkeypatch.setattr("getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    calls = []

    async def set_text(request):
        calls.append(request)
        return {"set": True, "window_title": request.window_title,
                "control_name": request.control_name, "method": "UI Automation ValuePattern"}

    monkeypatch.setattr("indus.tool_providers.set_window_text", set_text)
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        endpoint = BASE
        action = {"action": "desktop.set_text", "window_title": "Approved editor",
                  "control_name": "Search field", "content": "local fixture query"}
        assert client.post(endpoint + "/propose", json=action).status_code == 401
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        for invalid in (
            action | {"window_title": "Approved editor extra"},
            action | {"window_title": "Approved editor\n"},
            action | {"content": ""},
            action | {"content": "x" * (16 * 1024 + 1)},
            action | {"content": "bad\x00text"},
            action | {"content": "bad\x01text"},
            action | {"content": "safe\u202ehidden"},
        ):
            assert client.post(endpoint + "/propose", json=invalid).status_code == 403
        assert client.post(endpoint + "/propose", json=action | {"unexpected": "parameter"}).status_code == 422
        assert calls == []

        proposal = client.post(endpoint + "/propose", json=action)
        assert proposal.status_code == 200, proposal.text
        assert proposal.json()["preview"] == {
            "action": "desktop.set_text",
            "description": "Set text in one exactly named editable field in an owner-approved window.",
            "window_title": "Approved editor", "control_name": "Search field",
            "text": "local fixture query", "content_bytes": 19,
        }
        result = client.post(endpoint + "/execute", json={"token": proposal.json()["token"]})
        assert result.status_code == 200, result.text
        assert result.json() == {"set": True, "window_title": "Approved editor",
                                 "control_name": "Search field", "method": "UI Automation ValuePattern"}
        assert len(calls) == 1 and calls[0].content == "local fixture query"
        assert client.post(endpoint + "/execute", json={"token": proposal.json()["token"]}).status_code == 403
        assert len(calls) == 1

    audit = (tmp_path / "runtime-data" / "tool-audit.jsonl").read_text(encoding="utf-8")
    assert "local fixture query" not in audit and "Approved editor" not in audit
    assert '"action": "desktop.set_text"' in audit


def test_tool_history_is_bounded_and_project_scoped(tmp_path):
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    endpoint = BASE + "/history"
    assert client.get(endpoint).json() == {"events": []}
    assert client.get(endpoint, params={"limit": 51}).status_code == 422
    owner_policy(tmp_path)
    audit = tmp_path / "runtime-data" / "tool-audit.jsonl"
    # Simulate an old event outside the read window and an interrupted line.
    first = {"at": "2026-12-08T12:00:00Z", "project": "local", "action": "files.list", "result": "denied"}
    audit.write_bytes(json.dumps(first).encode() + b"\n" + b"x" * AUDIT_WINDOW + b"\n")
    assert client.post("/api/tools/other/propose", json={"action": "files.write"}).status_code == 403
    proposal = client.post(BASE + "/propose", json={
        "action": "files.write", "path": "private-filename.txt", "content": "Private history test",
    }).json()
    assert client.post(BASE + "/execute", json={"token": proposal["token"]}).status_code == 200
    with audit.open("ab") as stream:
        stream.write(b'{"at": "truncated"')
    response = client.get(endpoint, params={"limit": 2})
    assert response.status_code == 200
    assert [(event["action"], event["result"]) for event in response.json()["events"]] == [
        ("files.write", "succeeded"), ("files.write", "started"),
    ]
    assert set(response.json()["events"][0]) == {"at", "action", "result"}
    assert "truncated" not in response.text and "private-filename" not in response.text
    assert "Private history" not in response.text and proposal["token"] not in response.text
    assert [event["result"] for event in client.get(endpoint).json()["events"]] == [
        "succeeded", "started", "proposed",
    ]
    assert [event["result"] for event in client.get("/api/tools/other/history").json()["events"]] == ["denied"]


def test_desktop_tools_require_owner_approval_and_scoped_files(tmp_path, monkeypatch):
    from indus.owner_access import configure_owner

    owner_policy(tmp_path)
    base = "http://127.0.0.1:8765"
    tool = {"action": "clipboard.copy_file", "path": "fixture.txt"}
    reveal = {"action": "desktop.reveal_file", "path": "fixture.txt"}
    with TestClient(create_app(tmp_path), base_url=base) as client:
        assert tool["action"] not in client.get(BASE).json()["actions"]
        assert client.post(BASE + "/propose", json=tool).status_code == 403
        assert client.post(BASE + "/propose", json=reveal).status_code == 403
    password = "Disposable Clipboard fixture"
    monkeypatch.setattr("getpass.getpass", lambda _: password)
    data = tmp_path / "runtime-data"
    configure_owner(data)
    workspace = data / "workspaces" / "local"
    workspace.mkdir(parents=True)
    payload = "Private fixture ☀".encode("utf-8")
    (workspace / "fixture.txt").write_bytes(payload)
    calls = []

    async def run(options, contents, root, _description, **_kwargs):
        assert root == workspace
        calls.append((Path(options[0]).name, contents))

    monkeypatch.setattr("indus.tool_providers.run_python", run)
    with TestClient(create_app(tmp_path), base_url=base) as client:
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        proposed = client.post(BASE + "/propose", json=tool)
        if sys.platform != "win32":
            assert proposed.status_code == 403
            return
        approval = proposed.json()
        assert approval["preview"]["path"] == "fixture.txt" and not calls
        assert client.post(BASE + "/execute", json={"token": approval["token"]}).json() == {
            "copied_bytes": len(payload),
        }
        assert calls == [("windows_clipboard.py", payload)]
        assert client.post(BASE + "/execute", json={"token": approval["token"]}).status_code == 403
        assert "Private fixture" not in (data / "tool-audit.jsonl").read_text()
        denied = client.post(BASE + "/propose", json=reveal | {"path": "../outside.txt"})
        assert denied.status_code == 403
        selection = client.post(BASE + "/propose", json=reveal).json()
        assert len(calls) == 1 and selection["preview"]["path"] == "fixture.txt"
        assert client.post(BASE + "/execute", json={"token": selection["token"]}).json() == {"selected": True}
        assert calls[-1] == ("windows_desktop.py", str(workspace / "fixture.txt").encode("utf-8"))


@contextmanager
def local_site():
    writes = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:1/never")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            if self.path == "/ambiguous":
                buttons = b'<button>Duplicate</button><button>Duplicate</button>'
            else:
                buttons = (b'<button onclick="document.querySelector(\'#status\').textContent=\'Applied\';'
                           b'fetch(\'/mutate\',{method:\'POST\'}).catch(()=>{})">Apply setting</button>'
                           b'<p id="status">Waiting</p>')
            self.wfile.write(b'<title>Scoped fixture</title><a href="/next">Next page</a>'
                             b'<a href="/redirect">Blocked redirect</a>' + buttons)

        def do_POST(self):
            writes.append(self.path)
            self.send_response(204)
            self.end_headers()

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", writes
        finally:
            server.shutdown()
            worker.join(timeout=2)


@pytest.mark.skipif(not os.getenv("INDUS_TEST_TOOL_BROWSER"), reason="Requires opt-in and installed Chromium")
def test_live_browser_actions_against_local_fixture(tmp_path):
    with local_site() as (origin, writes):
        owner_policy(tmp_path, browser_origins={"local": [origin]})
        client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")

        def run(action, **data):
            proposed = client.post(BASE + "/propose", json={"action": action, "url": origin, **data})
            assert proposed.status_code == 200, proposed.text
            return client.post(BASE + "/execute", json={"token": proposed.json()["token"]})

        preview = client.post(BASE + "/propose", json={
            "action": "browser.follow", "url": origin, "link": "Next page",
        }).json()["preview"]
        assert preview["url"] == origin and preview["link"] == "Next page"
        assert client.post(BASE + "/propose", json={
            "action": "browser.inspect", "url": origin, "link": "Unexpected",
        }).status_code == 403
        assert run("browser.inspect").json()["title"] == "Scoped fixture"
        assert run("browser.follow", link="Next page").json()["url"] == origin + "/next"
        assert run("browser.screenshot").json()["png"].startswith("iVBORw0K")
        assert run("browser.follow", link="Blocked redirect").status_code == 403
        click = client.post(BASE + "/propose", json={
            "action": "browser.click", "url": origin, "link": "Apply setting",
        })
        assert click.status_code == 200 and click.json()["preview"]["link"] == "Apply setting"
        result = client.post(BASE + "/execute", json={"token": click.json()["token"]})
        assert result.status_code == 200, result.text
        assert "Applied" in result.json()["text"] and writes == []
        assert client.post(BASE + "/execute", json={"token": click.json()["token"]}).status_code == 403
        assert run("browser.click", link="Missing button").status_code == 403
        ambiguous = client.post(BASE + "/propose", json={
            "action": "browser.click", "url": origin + "/ambiguous", "link": "Duplicate",
        })
        assert ambiguous.status_code == 200
        assert client.post(BASE + "/execute", json={"token": ambiguous.json()["token"]}).status_code == 403
        assert client.post(BASE + "/propose", json={
            "action": "browser.click", "url": "http://127.0.0.1:1/", "link": "Apply setting",
        }).status_code == 403
