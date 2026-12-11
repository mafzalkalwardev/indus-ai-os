"""Opt-in end-to-end Windows UI Automation coverage using a minimized fixture app."""

import asyncio
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from fastapi.testclient import TestClient
import pytest

from indus.main import create_app
from indus.tool_providers import ToolDenied, ToolInput, invoke_window_button, set_window_text


def test_native_button_timeout_kills_hidden_worker(monkeypatch):
    calls = []

    class Process:
        returncode = None

        async def communicate(self, _payload):
            await asyncio.Future()

        def kill(self):
            self.returncode = -9

        async def wait(self):
            return self.returncode

    process = Process()

    async def launch(*args, **kwargs):
        calls.append((args, kwargs))
        return process

    async def timeout(awaitable, *, timeout):
        assert timeout == 8
        awaitable.close()
        raise TimeoutError

    monkeypatch.setattr("indus.tool_providers.sys.platform", "win32")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
    monkeypatch.setattr(asyncio, "wait_for", timeout)
    with pytest.raises(ToolDenied, match="timed out"):
        asyncio.run(invoke_window_button(ToolInput(
            action="desktop.invoke_button", window_title="Fixture", control_name="Run",
        )))
    assert process.returncode == -9
    assert calls[0][0][0] == "powershell.exe"
    assert "-WindowStyle" in calls[0][0] and "Hidden" in calls[0][0]


def test_native_text_worker_passes_bounded_approved_payload(monkeypatch):
    from indus.tool_providers import WINDOW_TEXT_COMMAND, WINDOW_TEXT_SCRIPT

    class Process:
        returncode = 0

        async def communicate(self, payload):
            self.payload = json.loads(payload)
            return (json.dumps({"set": True, "window_title": "Fixture", "control_name": "Query",
                                "method": "UI Automation ValuePattern"}).encode(), b"")

        async def wait(self):
            return self.returncode

    process = Process()
    calls = []

    async def launch(*args, **kwargs):
        calls.append((args, kwargs))
        return process

    monkeypatch.setattr("indus.tool_providers.sys.platform", "win32")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
    result = asyncio.run(set_window_text(ToolInput(
        action="desktop.set_text", window_title="Fixture", control_name="Query", content="approved text",
    )))
    assert result["set"] is True
    assert process.payload == {"window_title": "Fixture", "control_name": "Query", "content": "approved text"}
    assert calls[0][0][0] == "powershell.exe" and "-EncodedCommand" in calls[0][0]
    assert calls[0][1]["stdin"] is asyncio.subprocess.PIPE
    assert "ValuePattern" in WINDOW_TEXT_SCRIPT and len(WINDOW_TEXT_COMMAND) < 20000


def test_native_text_worker_rejects_mismatched_result_and_non_windows(monkeypatch):
    class Process:
        returncode = 0

        async def communicate(self, _payload):
            return (json.dumps({"set": True, "window_title": "Other", "control_name": "Query",
                                "method": "UI Automation ValuePattern"}).encode(), b"")

        def kill(self):
            self.returncode = -9

        async def wait(self):
            return self.returncode

    process = Process()

    async def launch(*_args, **_kwargs):
        return process

    request = ToolInput(action="desktop.set_text", window_title="Fixture", control_name="Query", content="text")
    monkeypatch.setattr("indus.tool_providers.sys.platform", "win32")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
    with pytest.raises(ToolDenied, match="did not match"):
        asyncio.run(set_window_text(request))
    monkeypatch.setattr("indus.tool_providers.sys.platform", "linux")
    with pytest.raises(ToolDenied, match="requires Windows"):
        asyncio.run(set_window_text(request))


def test_native_text_provider_rejects_control_and_bidi_input_before_launch(monkeypatch):
    launched = []

    async def launch(*_args, **_kwargs):
        launched.append(True)
        raise AssertionError("Invalid text must not launch the desktop worker")

    monkeypatch.setattr("indus.tool_providers.sys.platform", "win32")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
    invalid_requests = (
        ToolInput(action="desktop.set_text", window_title="Fixture", control_name="Query", content="bad\x01text"),
        ToolInput(action="desktop.set_text", window_title="Fixture", control_name="Query", content="bad\u202etext"),
        ToolInput(action="desktop.set_text", window_title="Fixture", control_name="Query\u202e", content="text"),
    )
    for request in invalid_requests:
        with pytest.raises(ToolDenied, match="nonempty visible text"):
            asyncio.run(set_window_text(request))
    assert launched == []


def test_native_text_timeout_kills_worker(monkeypatch):
    class Process:
        returncode = None

        async def communicate(self, _payload):
            await asyncio.Future()

        def kill(self):
            self.returncode = -9

        async def wait(self):
            return self.returncode

    process = Process()

    async def launch(*_args, **_kwargs):
        return process

    async def timeout(awaitable, *, timeout):
        assert timeout == 8
        awaitable.close()
        raise TimeoutError

    monkeypatch.setattr("indus.tool_providers.sys.platform", "win32")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
    monkeypatch.setattr(asyncio, "wait_for", timeout)
    with pytest.raises(ToolDenied, match="timed out"):
        asyncio.run(set_window_text(ToolInput(
            action="desktop.set_text", window_title="Fixture", control_name="Query", content="text",
        )))
    assert process.returncode == -9


@pytest.mark.skipif(
    sys.platform != "win32" or not os.getenv("INDUS_TEST_DESKTOP_UIA"),
    reason="Requires opt-in Windows UI Automation and the local desktop session",
)
def test_owner_approved_named_button_invokes_only_matching_fixture(tmp_path, monkeypatch):
    from indus.owner_access import configure_owner

    title = "INDUS disposable UIA " + str(os.getpid())
    button_name = "Apply local fixture"
    ready = tmp_path / "fixture-ready.txt"
    invoked = tmp_path / "fixture-invoked.txt"

    def quote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    fixture = f"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$forms = [System.Windows.Forms.Form].Assembly.Location
Add-Type -TypeDefinition @"
using System.Windows.Forms;
public class IndusNoActivateForm : Form {{
    protected override bool ShowWithoutActivation {{ get {{ return true; }} }}
    protected override CreateParams CreateParams {{
        get {{ var p = base.CreateParams; p.ExStyle |= 0x08000000 | 0x00000080; return p; }}
    }}
}}
"@ -ReferencedAssemblies $forms
$form = New-Object IndusNoActivateForm
$form.Text = {quote(title)}
$form.ShowInTaskbar = $false
$form.StartPosition = 'Manual'
$form.Location = [System.Drawing.Point]::new(
    [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea.Right - 220,
    [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea.Bottom - 90)
$form.Size = [System.Drawing.Size]::new(220, 80)
$form.Opacity = 0.01
$button = New-Object System.Windows.Forms.Button
$button.Name = {quote(button_name)}
$button.Text = {quote(button_name)}
$button.Dock = 'Fill'
$button.Add_Click({{
    [System.IO.File]::WriteAllText({quote(str(invoked))}, 'invoked')
    $duplicate = New-Object System.Windows.Forms.Button
    $duplicate.Name = {quote(button_name)}
    $duplicate.Text = {quote(button_name)}
    $duplicate.Dock = 'Top'
    $duplicate.Add_Click({{ [System.IO.File]::WriteAllText({quote(str(invoked))}, 'duplicate') }})
    $form.Controls.Add($duplicate)
}})
$form.Controls.Add($button)
$form.Add_Shown({{ [System.IO.File]::WriteAllText({quote(str(ready))}, 'ready') }})
[System.Windows.Forms.Application]::Run($form)
"""
    encoded_fixture = base64.b64encode(fixture.encode("utf-16-le")).decode("ascii")
    fixture_process = subprocess.Popen(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-WindowStyle", "Hidden",
         "-EncodedCommand", encoded_fixture],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and not ready.exists() and fixture_process.poll() is None:
            time.sleep(0.05)
        assert ready.exists() and fixture_process.poll() is None, "Disposable UIA fixture did not start"

        config = tmp_path / "config"
        config.mkdir()
        (config / "tool-policy.json").write_text(json.dumps({
            "enabled": True,
            "projects": {"local": ["desktop.invoke_button"]},
            "desktop_windows": {"local": [title]},
        }), encoding="utf-8")
        data = tmp_path / "runtime-data"
        password = "Disposable UI Automation fixture"
        monkeypatch.setattr("getpass.getpass", lambda _: password)
        configure_owner(data)

        with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
            endpoint = "/api/tools/local"
            request = {"action": "desktop.invoke_button", "window_title": title,
                       "control_name": button_name}
            assert client.post(endpoint + "/propose", json=request).status_code == 401
            token = client.post("/api/auth/login", json={"password": password}).json()["token"]
            client.headers["Authorization"] = "Bearer " + token
            assert client.post(endpoint + "/propose", json=request | {"window_title": title + " extra"}).status_code == 403
            assert client.post(endpoint + "/propose", json=request | {"window_title": title + "\n"}).status_code == 403

            proposal = client.post(endpoint + "/propose", json=request)
            assert proposal.status_code == 200, proposal.text
            preview = proposal.json()["preview"]
            assert preview["window_title"] == title and preview["control_name"] == button_name
            assert not invoked.exists()
            result = client.post(endpoint + "/execute", json={"token": proposal.json()["token"]})
            assert result.status_code == 200, result.text
            assert result.json() == {"invoked": True, "window_title": title, "control_name": button_name,
                                     "method": "Windows button message"}
            assert invoked.read_text(encoding="utf-8") == "invoked"
            assert client.post(endpoint + "/execute", json={"token": proposal.json()["token"]}).status_code == 403
            ambiguous = client.post(endpoint + "/propose", json=request)
            assert ambiguous.status_code == 200
            assert client.post(endpoint + "/execute", json={"token": ambiguous.json()["token"]}).status_code == 403
            assert invoked.read_text(encoding="utf-8") == "invoked"

        audit = (data / "tool-audit.jsonl").read_text(encoding="utf-8")
        assert title not in audit and button_name not in audit
        assert '"action": "desktop.invoke_button"' in audit
    finally:
        if fixture_process.poll() is None:
            fixture_process.terminate()
            fixture_process.wait(timeout=3)
