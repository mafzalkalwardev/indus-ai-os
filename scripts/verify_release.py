"""Exercise a packaged release, backup and recovery in a temporary local runtime."""

import argparse
from contextlib import closing, contextmanager
import hashlib
import http.client
import json
from pathlib import Path
import re
import shutil
import signal
import socket
import sqlite3
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


def invoke(home, *args):
    result = subprocess.run([sys.executable, "-m", "indus.maintenance", "--home", str(home), *args],
                            capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Maintenance command failed")


def request(port, path, method="GET", body=None, *, expected_status=None, token=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        headers = {"Content-Type": "application/json"} if body is not None else {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        connection.request(method, path, body=json.dumps(body) if body else None,
                           headers=headers)
        response = connection.getresponse()
        if (response.status >= 400 if expected_status is None else response.status != expected_status):
            raise RuntimeError(f"{method} {path} returned HTTP {response.status}")
        return response.read()
    finally:
        connection.close()


@contextmanager
def launched(home, port):
    start = time.perf_counter()
    options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {}
    process = subprocess.Popen(
        [sys.executable, "-m", "indus.maintenance", "--home", str(home), "start-active"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **options,
    )
    ready = False
    try:
        while process.poll() is None and time.perf_counter() - start < 20:
            try:
                ready = json.loads(request(port, "/health")) == {"status": "ok"}
            except (OSError, RuntimeError):
                time.sleep(.1)
            if ready:
                break
        if not ready:
            if process.poll() is None:
                raise RuntimeError("Packaged runtime did not start before the deadline")
            raise RuntimeError(process.communicate()[0])
        yield (time.perf_counter() - start) * 1000
    finally:
        if process.poll() is None:
            try:
                process.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGTERM)
                logs = process.communicate(timeout=15)[0]
                if ready and "Application shutdown complete" not in logs:
                    raise RuntimeError(f"Packaged shutdown not verified\n{logs}")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate(timeout=5)


def run_staged_cli(home: Path, digest: str, target: Path, password: str, *args: str):
    staged = home / "runtime-data" / "maintenance" / "releases" / digest / "backend"
    bootstrap = (
        "import sys; from unittest.mock import patch; "
        "sys.path.insert(0, sys.argv.pop(1)); "
        "from indus.main import main; password=sys.stdin.read(); "
        "patch('indus.main.require_terminal').start(); "
        "patch('getpass.getpass', return_value=password).start(); main()"
    )
    subprocess.run(
        [sys.executable, "-I", "-B", "-c", bootstrap, str(staged), "--home", str(target), *args],
        input=password, capture_output=True, text=True, check=True, timeout=15,
    )


def verify_encrypted_recovery(home: Path, digest: str, conversation: str):
    archive, recovery_home = home / "recovery.indus", home / "encrypted restore"
    for target, command, flag in (
        (home, "backup-encrypted", "--backup-to"),
        (recovery_home, "restore-encrypted", "--backup-from"),
    ):
        run_staged_cli(home, digest, target, "Disposable package backup passphrase", command, flag, str(archive))
    database = recovery_home / "runtime-data" / "memory.sqlite3"
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as snapshot:
        row = snapshot.execute("SELECT title FROM conversations WHERE id=?", (conversation,)).fetchone()
        if row != ("Release restore fixture",):
            raise RuntimeError("Encrypted restore did not preserve the fixture conversation")


def verify_approvals(port: int, token: str):
    inbox = "/api/projects/local/approvals"
    tasks = "/api/projects/local/tasks"
    tools = "/api/tools/local"
    request(port, inbox, expected_status=401)
    request(port, tools + "/pending", expected_status=401)
    task = json.loads(request(port, tasks, "POST", {"key": "release-review", "recipe": "memory-report"},
                              token=token))
    items = json.loads(request(port, inbox, token=token))["items"]
    if items != [{"kind": "task", "id": task["id"], "title": "memory-report"}]:
        raise RuntimeError("Packaged approvals did not list the workflow awaiting review")
    request(port, f"{tasks}/{task['id']}/cancel", "POST", token=token)
    proposed = json.loads(request(port, tools + "/propose", "POST", {"action": "diagnostics.resources"}, token=token))
    pending = json.loads(request(port, tools + "/pending", token=token))["items"]
    if len(pending) != 1 or any(pending[0][key] != proposed[key] for key in ("token", "preview")):
        raise RuntimeError("Packaged approvals did not return the original pending tool preview")
    approval = {"token": proposed["token"]}
    request(port, tools + "/execute", "POST", approval, token=token)
    request(port, tools + "/execute", "POST", approval, expected_status=403, token=token)
    if (json.loads(request(port, inbox, token=token))["items"]
            or json.loads(request(port, tools + "/pending", token=token))["items"]):
        raise RuntimeError("Packaged approvals retained resolved requests")


def verify(archive: Path, expected: str):
    with archive.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != expected:
            raise RuntimeError("Package checksum did not match")
    with TemporaryDirectory(prefix="indus release ") as temporary:
        home = Path(temporary)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        (home / "config").mkdir()
        config = home / "config" / "runtime-defaults.json"
        config.write_text(json.dumps({"port": port}), encoding="utf-8")
        (config.parent / "tool-policy.json").write_text(json.dumps({
            "enabled": True, "projects": {"local": ["files.write", "diagnostics.resources"]},
        }), encoding="utf-8")
        invoke(home, "stage", "release", str(archive), "--sha256", expected)
        invoke(home, "activate", "release", expected)
        with launched(home, port) as startup_ms:
            html = request(port, "/").decode("utf-8")
            js = re.search(r'src="(/assets/[^"]+\.js)"', html)
            if not js or len(request(port, js.group(1))) < 1024:
                raise RuntimeError("Packaged dashboard assets did not load")
            samples = []
            for _ in range(20):
                before = time.perf_counter()
                request(port, "/health")
                samples.append((time.perf_counter() - before) * 1000)
            hardware = json.loads(request(port, "/api/hardware"))["profile"]
            tools = "/api/tools/local"
            proposed = json.loads(request(port, tools + "/propose", "POST", {
                "action": "files.write", "path": "release-fixture.txt", "content": "Disposable release fixture",
            }))
            if proposed["preview"]["path"] != "release-fixture.txt":
                raise RuntimeError("Packaged tool preview did not match")
            request(port, tools + "/execute", "POST", {"token": proposed["token"]})
            probe = json.loads(request(port, tools + "/propose", "POST", {"action": "diagnostics.resources"}))
            diagnosis = json.loads(request(port, tools + "/execute", "POST", {"token": probe["token"]}))
            events = json.loads(request(port, tools + "/history"))["events"]
            completed = {event["action"] for event in events if event["result"] == "succeeded"}
            if diagnosis["hardware"]["os"] != hardware["os"] or completed != {"files.write", "diagnostics.resources"}:
                raise RuntimeError("Packaged tool results were not recorded")
            base = "/api/projects/local/conversations"
            item = json.loads(request(port, base, "POST", {"title": "Release restore fixture"}))
            excluded = "/api/projects/excluded/conversations"
            hidden = json.loads(request(port, excluded, "POST", {"title": "Excluded release fixture"}))
        backup = home / "backup.sqlite3"
        verify_encrypted_recovery(home, expected, item["id"])
        subprocess.run([sys.executable, "-m", "indus", "--home", str(home), "backup", "--backup-to", str(backup)],
                       capture_output=True, text=True, check=True, timeout=15)
        # Keep maintenance and original storage intact. Replace only the
        # temporary fixture database to exercise the documented restore path.
        database = home / "runtime-data" / "memory.sqlite3"
        database.rename(database.with_suffix(".before.sqlite3"))
        shutil.copyfile(backup, database)
        discovery_projects = [
            "local", "discovery-knowledge", "discovery-task", "discovery-schedule",
            "discovery-goal", "discovery-business", "discovery-workspace", "discovery-context",
        ]
        with closing(sqlite3.connect(database)) as snapshot:
            snapshot.execute("INSERT INTO knowledge (id,project,title,uri,filename,body,sha256,provenance) "
                             "VALUES ('knowledge','discovery-knowledge','Fixture',NULL,NULL,'Fixture',?,'release')",
                             ("0" * 64,))
            snapshot.execute("INSERT INTO jobs (id,project,recipe,request_key,status,available_at) "
                             "VALUES ('job','discovery-task','host-report','fixture','approval',1)")
            snapshot.execute("INSERT INTO schedules VALUES ('schedule','discovery-schedule','host-report',60,1,0)")
            snapshot.execute("INSERT INTO goals (id,project,specification,state,priority) "
                             "VALUES ('goal','discovery-goal','{}','WAITING_FOR_APPROVAL',0)")
            snapshot.execute("INSERT INTO integrations "
                             "(id,project,request_key,account,kind,payload,status) "
                             "VALUES ('business','discovery-business','fixture','','invoice.draft','{}','proposal')")
            snapshot.execute("INSERT INTO developer_workspaces (id,project,name,editable) "
                             "VALUES ('workspace','discovery-workspace','Fixture','[]')")
            snapshot.execute("INSERT INTO context_notes "
                             "(id,project,kind,body,fingerprint,created_at) "
                             "VALUES ('note','discovery-context','project','Fixture','fingerprint',1)")
            snapshot.commit()
        password = "Disposable package owner passphrase"
        run_staged_cli(home, expected, home, password, "initialize-owner")
        config.write_text(json.dumps({"port": port}), encoding="utf-8")
        with launched(home, port):
            token = json.loads(request(port, "/api/auth/login", "POST", {"password": password}))['token']
            projects = json.loads(request(port, "/api/projects", token=token))
            expected_discovery = set(discovery_projects) | {"excluded"}
            if {project["id"] for project in projects} != expected_discovery:
                raise RuntimeError("Packaged project discovery missed a scoped-store-only project")
        config.write_text(json.dumps({"port": port, "allowed_projects": ["local"]}), encoding="utf-8")
        with launched(home, port):
            token = json.loads(request(port, "/api/auth/login", "POST", {"password": password}))["token"]
            restored = json.loads(request(port, base + "/" + item["id"], token=token))
            if restored["title"] != "Release restore fixture":
                raise RuntimeError("Restored conversation was not found")
            projects = json.loads(request(port, "/api/projects", token=token))
            if [project["id"] for project in projects] != ["local"]:
                raise RuntimeError("Packaged project discovery did not apply the runtime allowlist")
            request(port, f"{excluded}/{hidden['id']}", expected_status=403, token=token)
            request(port, excluded, "POST", {"title": "Denied release write"}, expected_status=403, token=token)
            request(port, "/api/tools/excluded", expected_status=403, token=token)
            verify_approvals(port, token)
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as snapshot:
            row = snapshot.execute("SELECT title FROM conversations WHERE id=?", (hidden["id"],)).fetchone()
            if row != ("Excluded release fixture",):
                raise RuntimeError("Project restriction removed the previously stored conversation")
        return {
            "sha256": expected, "platform": hardware["os"], "architecture": hardware["arch"],
            "startup_ms": round(startup_ms, 2), "health_median_ms": round(statistics.median(samples), 2),
            "health_p95_ms": round(sorted(samples)[18], 2), "requests": len(samples),
            "assets": "passed", "shutdown": "passed", "backup_restore": "passed", "tool_history": "passed",
            "encrypted_recovery": "passed", "project_access": "passed", "project_discovery": "passed",
            "approvals": "passed",
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    archive = args.archive.resolve()
    expected = args.sha256 or archive.with_suffix(".zip.sha256").read_text(encoding="ascii").split()[0]
    print(json.dumps(verify(archive, expected), indent=2))


if __name__ == "__main__":
    main()
