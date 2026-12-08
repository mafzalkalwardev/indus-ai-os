import asyncio
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading

from fastapi.testclient import TestClient
import pytest

from indus.main import create_app
from indus.tool_broker import ACTIONS, COMMANDS, ToolBroker, ToolDenied, ToolInput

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
    assert execute(propose("files.read", path="../outside.txt")).status_code == 403
    for name in ("C:/outside", "sub//file", "nul.txt", "link\\name"):
        assert execute(propose("files.read", path=name)).status_code == 403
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


def test_revalidate_policy_and_cancel_running_command(tmp_path, monkeypatch):
    owner_policy(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    broker = ToolBroker(tmp_path, data)
    request = ToolInput(action="files.list")
    token = broker.prepare("local", request)
    (tmp_path / "config" / "tool-policy.json").unlink()

    async def run():
        with pytest.raises(ToolDenied, match="no longer permitted"):
            await broker.execute("local", token)
        owner_policy(tmp_path)
        write = ToolInput(action="files.write", path="text.txt", content="one")
        await broker.execute("local", broker.prepare("local", write))
        monkeypatch.setitem(COMMANDS, "terminal.lines", "import time; time.sleep(20)")
        command = ToolInput(action="terminal.lines", path="text.txt")
        with pytest.raises(ToolDenied, match="timed out"):
            await broker.execute("local", broker.prepare("local", command))
        pending = asyncio.create_task(broker.execute("local", broker.prepare("local", command)))
        while broker.running is None:
            await asyncio.sleep(.01)
        await asyncio.sleep(.08)
        broker.stop()
        with pytest.raises(ToolDenied, match="stopped"):
            await pending
        assert broker.running is None

    asyncio.run(run())


@contextmanager
def local_site():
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
            self.wfile.write(b'<title>Scoped fixture</title><a href="/next">Next page</a>'
                             b'<a href="/redirect">Blocked redirect</a>')

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join(timeout=2)


@pytest.mark.skipif(not os.getenv("INDUS_TEST_TOOL_BROWSER"), reason="Requires opt-in and installed Chromium")
def test_live_browser_actions_against_local_fixture(tmp_path):
    with local_site() as origin:
        owner_policy(tmp_path, browser_origins={"local": [origin]})
        client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")

        def run(action, **data):
            proposed = client.post(BASE + "/propose", json={"action": action, "url": origin, **data})
            assert proposed.status_code == 200, proposed.text
            return client.post(BASE + "/execute", json={"token": proposed.json()["token"]})

        assert run("browser.inspect").json()["title"] == "Scoped fixture"
        assert run("browser.follow", link="Next page").json()["url"] == origin + "/next"
        assert run("browser.screenshot").json()["png"].startswith("iVBORw0K")
        assert run("browser.follow", link="Blocked redirect").status_code == 403
