"""Native clipboard checks run only in a disposable hosted Windows session."""

import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("GITHUB_ACTIONS") != "true"
    or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted",
    reason="Native write and readback require a disposable GitHub-hosted Windows runner",
)
def test_native_clipboard_round_trip():
    script = Path(__file__).resolve().parents[1] / "backend/indus/windows_clipboard.py"
    subprocess.run([sys.executable, "-I", "-B", str(script)], input="Disposable INDUS fixture ☀".encode("utf-8"),
                   capture_output=True, check=True, timeout=15)
    result = subprocess.run([sys.executable, "-I", "-c", r"""
import ctypes as c
from ctypes import wintypes as w
user = c.WinDLL("user32", use_last_error=True)
kernel = c.WinDLL("kernel32", use_last_error=True)
user.GetClipboardData.argtypes = [w.UINT]
user.GetClipboardData.restype = w.HGLOBAL
kernel.GlobalLock.argtypes = [w.HGLOBAL]
kernel.GlobalLock.restype = w.LPVOID
kernel.GlobalUnlock.argtypes = [w.HGLOBAL]
user.RegisterClipboardFormatW.argtypes = [w.LPCWSTR]
if not user.OpenClipboard(None):
    raise c.WinError(c.get_last_error())
try:
    private = user.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
    assert private and user.IsClipboardFormatAvailable(private)
    handle = user.GetClipboardData(13)
    assert handle
    pointer = kernel.GlobalLock(handle)
    assert pointer
    try:
        assert c.wstring_at(pointer) == "Disposable INDUS fixture \u2600"
    finally:
        kernel.GlobalUnlock(handle)
finally:
    user.EmptyClipboard()
    user.CloseClipboard()
"""], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("GITHUB_ACTIONS") != "true"
    or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted",
    reason="Native Explorer launch requires a disposable GitHub-hosted Windows runner",
)
def test_native_explorer_accepts_disposable_workspace_item(tmp_path):
    script = Path(__file__).resolve().parents[1] / "backend/indus/windows_desktop.py"
    workspace = tmp_path / "workspace with spaces"
    workspace.mkdir()
    item = workspace / "fixture.txt"
    item.write_text("Disposable Explorer fixture", encoding="utf-8")
    result = subprocess.run([sys.executable, "-I", "-B", str(script)], input=str(item).encode("utf-8"),
                            capture_output=True, timeout=15)
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
