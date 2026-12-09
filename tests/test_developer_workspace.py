from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient

from indus.main import create_app
from indus.owner_access import configure_owner


def test_disposable_python_repair_and_rollback(tmp_path, monkeypatch):
    password = "Disposable workspace test passphrase"
    monkeypatch.setattr("getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    outputs = iter([
        '{"summary":"escape","edits":{"../outside.py":"pass"}}',
        '{"summary":"correct addition","edits":{"calculator.py":"def add(a, b):\\n    return a + b\\n"}}',
    ])

    class ModelFixture:
        async def stream(self, prompt, limit, **options):
            assert '"editable": ["calculator.py"]' in prompt
            assert limit == 512 and options["require_chat_template"]
            yield next(outputs)

    client = TestClient(create_app(tmp_path, manager_factory=lambda *_: ModelFixture()),
                        base_url="http://127.0.0.1:8765")
    root = "/api/projects/fixture/developer"
    assert client.get(root).status_code == 401
    token = client.post("/api/auth/login", json={"password": password}).json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    assert client.post(root, json={"name": "escape", "files": {"../bad.py": ""}, "editable": ["ok.py"]}).status_code == 422
    initial = {"calculator.py": "def add(a, b):\n    return a - b\n",
               "acceptance.py": "from calculator import add\nassert add(2, 3) == 5\n"}
    create = {"name": "Calculator fixture", "files": initial, "editable": ["calculator.py"]}
    created = client.post(root, json=create).json()
    path = root + "/" + created["id"]
    assert client.get(path.replace("/fixture/", "/other/")).status_code == 404
    assert client.post(path + "/plan", json={"objective": "Fix addition"}).status_code == 409
    preview = client.post(path + "/plan", json={"objective": "Fix addition"}).json()
    assert "+    return a + b" in preview["diff"]
    assert client.get(path).json()["revision"] == 0
    review = path + "/proposals/" + preview["id"]
    stale = client.post(path + "/proposals", json={
        "base": 0, "summary": "Alternative", "edits": {"calculator.py": "def add(a, b):\n    return sum((a, b))\n"},
    }).json()
    inbox = "/api/projects/fixture/approvals"
    assert {item["id"] for item in client.get(inbox).json()["items"]} == {preview["id"], stale["id"]}
    assert client.get("/api/projects/other/approvals").json()["items"] == []
    assert client.get(review).json() == preview
    assert client.get(review.replace("/fixture/", "/other/")).status_code == 404
    apply = review + "/apply"
    applied = client.post(apply).json()
    assert applied["revision"] == 1
    assert client.post(apply).status_code == 409
    assert client.get(review).status_code == 409
    assert client.get(path + "/proposals/" + stale["id"]).status_code == 409
    assert client.get(inbox).json()["items"] == []
    assert all(item["passed"] for item in client.get(path + "/check").json()["files"])

    def acceptance(files, expected):
        directory = tmp_path / ("replacement" if expected else "original")
        directory.mkdir()
        for name, source in files.items():
            (directory / name).write_text(source, encoding="utf-8")
        result = subprocess.run([sys.executable, "-c",
                                 "import runpy; runpy.run_path('acceptance.py')"],
                                cwd=directory, capture_output=True, timeout=5)
        assert (result.returncode == 0) is expected

    acceptance(initial, False)
    acceptance(applied["files"], True)
    restored = client.post(path + "/restore", json={"revision": 0, "current": 1}).json()
    assert restored["revision"] == 2 and restored["files"] == initial


def test_syntax_check_does_not_import_snapshot(tmp_path, monkeypatch):
    password = "Disposable syntax test passphrase"
    monkeypatch.setattr("getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    token = client.post("/api/auth/login", json={"password": password}).json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    marker = tmp_path / "unexpected"
    code = f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
    root = "/api/projects/fixture/developer"
    created = client.post(root, json={"name": "Syntax fixture", "editable": ["main.py"],
                                    "files": {"main.py": code, "invalid.py": "return 1\n"}}).json()
    report = client.get(root + "/" + created["id"] + "/check").json()
    assert {item["path"]: item["passed"] for item in report["files"]} == {"main.py": True, "invalid.py": False}
    assert not Path(marker).exists()
