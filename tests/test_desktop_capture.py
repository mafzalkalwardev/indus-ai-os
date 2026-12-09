import asyncio
from base64 import b64encode
import base64
import json
import os
import struct
import sys
import zlib

from fastapi.testclient import TestClient
import pytest

from indus.main import create_app
from indus.tool_broker import ACTIONS
from indus.tool_providers import TOOLS, ToolDenied, ToolInput
from indus.windows_capture import MAX_PNG_BYTES, CaptureError, capture_primary_display, capture_selected_display, list_connected_displays


def png(width=640, height=480):
    def chunk(kind, data):
        payload = kind + data
        return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xffffffff)

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    pixels = b"\x00" + b"\x00\x00\x00\xff" * width
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(pixels * height)) + chunk(b"IEND", b""))


def owner_policy(home):
    config = home / "config"
    config.mkdir(exist_ok=True)
    (config / "tool-policy.json").write_text(
        json.dumps({"enabled": True, "projects": {"local": sorted(ACTIONS)}})
    )


def test_selected_display_preview_requires_a_windows_display_identifier():
    display_id = r"\\.\DISPLAY2"
    request = ToolInput(action="desktop.screenshot_display", display_id=display_id)
    assert TOOLS[request.action].preview(request)["display_id"] == display_id
    with pytest.raises(ToolDenied, match="Windows display identifier"):
        TOOLS[request.action].preview(request.model_copy(update={"display_id": "DISPLAY2; shutdown"}))
    with pytest.raises(ToolDenied, match="only for selected display"):
        TOOLS["desktop.screenshot"].preview(ToolInput(action="desktop.screenshot", display_id=display_id))


def test_selected_display_capture_validates_bounded_result(monkeypatch):
    image = png()
    display_id = r"\\.\DISPLAY2"

    class Process:
        returncode = 0

        async def communicate(self, payload):
            assert json.loads(payload) == {"display_id": display_id}
            return json.dumps({"display_id": display_id, "png": b64encode(image).decode("ascii")}).encode(), b""

    async def create(*args, **kwargs):
        assert args[0] == "powershell.exe"
        assert kwargs["stdin"] == asyncio.subprocess.PIPE
        return Process()

    monkeypatch.setattr("indus.windows_capture.sys.platform", "win32")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", create)
    result = asyncio.run(capture_selected_display(display_id))
    assert result == {"png": b64encode(image).decode("ascii"), "width": 640, "height": 480,
                     "scope": "selected-display", "display_id": display_id}
    with pytest.raises(CaptureError, match="identifier is invalid"):
        asyncio.run(capture_selected_display("DISPLAY2;shutdown"))


def test_connected_display_discovery_validates_helper_output(monkeypatch):
    display_id = r"\\.\DISPLAY2"
    screens = [{"display_id": display_id, "primary": False, "width": 1920, "height": 1080}]

    class Process:
        returncode = 0

        async def communicate(self):
            return json.dumps(screens).encode("utf-8"), b""

    async def create(*args, **kwargs):
        assert args[0] == "powershell.exe"
        assert kwargs["stdin"] == asyncio.subprocess.DEVNULL
        assert "PATH" in kwargs["env"] or "SYSTEMROOT" in kwargs["env"]
        return Process()

    monkeypatch.setattr("indus.windows_capture.sys.platform", "win32")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", create)
    assert asyncio.run(list_connected_displays()) == screens
    screens[0]["display_id"] = "DISPLAY2;shutdown"
    with pytest.raises(CaptureError, match="unsupported screen"):
        asyncio.run(list_connected_displays())


def test_display_discovery_requires_project_action_grant(tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    (config / "tool-policy.json").write_text(json.dumps({
        "enabled": True, "projects": {"local": ["desktop.screenshot"]},
    }), encoding="utf-8")
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    assert client.get("/api/tools/local/displays").status_code == 403


def test_selected_display_capture_timeout_kills_helper(monkeypatch):
    class Process:
        returncode = None

        def __init__(self):
            self.killed = False

        async def communicate(self, _payload):
            await asyncio.Future()

        def kill(self):
            self.killed = True
            self.returncode = -1

        async def wait(self):
            return self.returncode

    process = Process()

    async def create(*_args, **_kwargs):
        return process

    async def timeout(operation, *_args, **_kwargs):
        operation.close()
        raise TimeoutError

    monkeypatch.setattr("indus.windows_capture.sys.platform", "win32")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", create)
    monkeypatch.setattr(asyncio, "wait_for", timeout)
    with pytest.raises(CaptureError, match="timed out"):
        asyncio.run(capture_selected_display(r"\\.\DISPLAY2"))
    assert process.killed


def approved_capture(tmp_path):
    from indus.owner_access import configure_owner

    password = "Disposable desktop capture fixture"
    data = tmp_path / "runtime-data"
    configure_owner(data)
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/tools/local").status_code == 401
        assert client.post("/api/tools/local/propose", json={"action": "desktop.screenshot"}).status_code == 401
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        proposal = client.post("/api/tools/local/propose", json={"action": "desktop.screenshot"})
        assert proposal.status_code == 200, proposal.text
        assert "full primary display" in proposal.json()["preview"]["description"]
        result = client.post("/api/tools/local/execute", json={"token": proposal.json()["token"]})
        return result


@pytest.mark.skipif(sys.platform != "win32", reason="Primary display tools are Windows-only")
def test_desktop_capture_requires_owner_and_one_use_approval(tmp_path, monkeypatch):
    from indus.owner_access import configure_owner

    password = "Disposable desktop capture fixture"
    monkeypatch.setattr("getpass.getpass", lambda _: password)
    owner_policy(tmp_path)
    data = tmp_path / "runtime-data"
    configure_owner(data)
    image = b64encode(png()).decode("ascii")
    captured = []

    async def fixture_capture():
        captured.append(True)
        return {"png": image, "width": 640, "height": 480, "scope": "primary-display"}

    monkeypatch.setattr("indus.windows_capture.capture_primary_display", fixture_capture)
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/tools/local").status_code == 401
        assert client.post("/api/tools/local/propose", json={"action": "desktop.screenshot"}).status_code == 401
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        proposal = client.post("/api/tools/local/propose", json={"action": "desktop.screenshot"})
        assert proposal.status_code == 200 and not captured
        assert "full primary display" in proposal.json()["preview"]["description"]
        executed = client.post("/api/tools/local/execute", json={"token": proposal.json()["token"]})
        assert executed.status_code == 200, executed.text
        assert executed.json() == {"png": image, "width": 640, "height": 480, "scope": "primary-display"}
        assert captured == [True]
        assert client.post("/api/tools/local/execute", json={"token": proposal.json()["token"]}).status_code == 403
    audit = (data / "tool-audit.jsonl").read_text(encoding="utf-8")
    assert image not in audit and '"action": "desktop.screenshot"' in audit


@pytest.mark.skipif(sys.platform != "win32", reason="Selected display tools are Windows-only")
def test_selected_display_capture_requires_owner_preview_and_single_use(tmp_path, monkeypatch):
    from indus.owner_access import configure_owner

    password = "Disposable selected display fixture"
    monkeypatch.setattr("getpass.getpass", lambda _: password)
    owner_policy(tmp_path)
    data = tmp_path / "runtime-data"
    configure_owner(data)
    display_id = r"\\.\DISPLAY2"
    image = b64encode(png()).decode("ascii")
    captured = []

    async def fixture_capture(selected):
        captured.append(selected)
        return {"png": image, "width": 640, "height": 480,
                "scope": "selected-display", "display_id": selected}

    async def fixture_displays():
        return [{"display_id": display_id, "primary": False, "width": 1920, "height": 1080}]

    monkeypatch.setattr("indus.windows_capture.capture_selected_display", fixture_capture)
    monkeypatch.setattr("indus.windows_capture.list_connected_displays", fixture_displays)
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/tools/local/displays").status_code == 401
        assert client.post("/api/tools/local/propose", json={
            "action": "desktop.screenshot_display", "display_id": display_id,
        }).status_code == 401
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        assert client.get("/api/tools/local/displays").json() == {"displays": [
            {"display_id": display_id, "primary": False, "width": 1920, "height": 1080},
        ]}
        proposal = client.post("/api/tools/local/propose", json={
            "action": "desktop.screenshot_display", "display_id": display_id,
        })
        assert proposal.status_code == 200
        assert proposal.json()["preview"]["display_id"] == display_id
        assert captured == []
        result = client.post("/api/tools/local/execute", json={"token": proposal.json()["token"]})
        assert result.status_code == 200
        assert result.json() == {"png": image, "width": 640, "height": 480,
                                 "scope": "selected-display", "display_id": display_id}
        assert captured == [display_id]
        assert client.post("/api/tools/local/execute", json={"token": proposal.json()["token"]}).status_code == 403
    audit = (data / "tool-audit.jsonl").read_text(encoding="utf-8")
    assert image not in audit and display_id not in audit


@pytest.mark.skipif(sys.platform != "win32", reason="The native capture process is Windows-only")
def test_primary_display_capture_validates_bounded_png(monkeypatch):
    image = png()

    class Process:
        returncode = 0

        async def communicate(self):
            return b64encode(image), b""

    async def create(*args, **kwargs):
        assert args[0] == "powershell.exe"
        assert kwargs["stdin"] == asyncio.subprocess.DEVNULL
        return Process()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", create)
    result = asyncio.run(capture_primary_display())
    assert result["width"] == 640 and result["height"] == 480
    assert result["scope"] == "primary-display"
    assert b64encode(image).decode("ascii") == result["png"]
    assert len(image) <= MAX_PNG_BYTES


@pytest.mark.skipif(sys.platform != "win32", reason="The native capture process is Windows-only")
def test_primary_display_capture_timeout_kills_helper(monkeypatch):
    class Process:
        returncode = None

        def __init__(self):
            self.killed = False

        async def communicate(self):
            return b"", b""

        def kill(self):
            self.killed = True
            self.returncode = -1

        async def wait(self):
            return self.returncode

    process = Process()

    async def create(*_args, **_kwargs):
        return process

    async def timeout(operation, *_args, **_kwargs):
        operation.close()
        raise TimeoutError

    monkeypatch.setattr(asyncio, "create_subprocess_exec", create)
    monkeypatch.setattr(asyncio, "wait_for", timeout)
    with pytest.raises(CaptureError, match="timed out"):
        asyncio.run(capture_primary_display())
    assert process.killed


@pytest.mark.parametrize("output_case", ["not-png", "bad-crc"])
@pytest.mark.skipif(sys.platform != "win32", reason="The native capture process is Windows-only")
def test_primary_display_capture_rejects_bad_output(monkeypatch, output_case):
    image = png()
    if output_case == "bad-crc":
        image = image[:-1] + bytes((image[-1] ^ 1,))
    else:
        image = b"not a PNG"

    class Process:
        returncode = 0

        async def communicate(self):
            return b64encode(image), b""

    async def create(*_args, **_kwargs):
        return Process()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", create)
    reason = "corrupt image" if output_case == "bad-crc" else "invalid image data"
    with pytest.raises(CaptureError, match=reason):
        asyncio.run(capture_primary_display())


@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("INDUS_TEST_DESKTOP_CAPTURE") != "1",
    reason="Captures the current primary display; opt in only for a disposable local test session",
)
def test_live_primary_display_capture_through_approved_broker(tmp_path, monkeypatch):
    import getpass

    password = "Disposable desktop capture fixture"
    monkeypatch.setattr(getpass, "getpass", lambda _: password)
    owner_policy(tmp_path)
    result = approved_capture(tmp_path)
    assert result.status_code == 200, result.text
    payload = result.json()
    image = base64.b64decode(payload["png"], validate=True)
    assert image.startswith(b"\x89PNG\r\n\x1a\n") and len(image) <= MAX_PNG_BYTES
    assert 1 <= payload["width"] <= 4096 and 1 <= payload["height"] <= 2160
    assert payload["scope"] == "primary-display"


@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("INDUS_TEST_DESKTOP_CAPTURE") != "1",
    reason="Captures one attached display; opt in only for a disposable local test session",
)
def test_live_selected_display_capture_through_approved_broker(tmp_path, monkeypatch):
    import getpass

    password = "Disposable selected display fixture"
    monkeypatch.setattr(getpass, "getpass", lambda _: password)
    owner_policy(tmp_path)
    data = tmp_path / "runtime-data"
    from indus.owner_access import configure_owner
    configure_owner(data)
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        token = client.post("/api/auth/login", json={"password": password}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        screens = client.get("/api/tools/local/displays")
        assert screens.status_code == 200, screens.text
        display_id = sorted(screens.json()["displays"], key=lambda screen: screen["primary"])[0]["display_id"]
        proposal = client.post("/api/tools/local/propose", json={
            "action": "desktop.screenshot_display", "display_id": display_id,
        })
        assert proposal.status_code == 200 and proposal.json()["preview"]["display_id"] == display_id
        result = client.post("/api/tools/local/execute", json={"token": proposal.json()["token"]})
    assert result.status_code == 200, result.text
    payload = result.json()
    image = base64.b64decode(payload["png"], validate=True)
    assert image.startswith(b"\x89PNG\r\n\x1a\n") and len(image) <= MAX_PNG_BYTES
    assert 1 <= payload["width"] <= 4096 and 1 <= payload["height"] <= 2160
    assert payload["scope"] == "selected-display" and payload["display_id"] == display_id


@pytest.mark.skipif(sys.platform == "win32", reason="This platform denial is for non-Windows hosts")
def test_primary_display_capture_is_not_advertised_off_windows(tmp_path):
    owner_policy(tmp_path)
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    assert "desktop.screenshot" not in client.get("/api/tools/local").json()["actions"]
    assert "desktop.screenshot_display" not in client.get("/api/tools/local").json()["actions"]
    assert client.post("/api/tools/local/propose", json={"action": "desktop.screenshot"}).status_code == 403
    assert client.post("/api/tools/local/propose", json={
        "action": "desktop.screenshot_display", "display_id": r"\\.\DISPLAY1",
    }).status_code == 403
