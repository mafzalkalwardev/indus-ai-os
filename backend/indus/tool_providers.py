"""Bounded implementations of registered local tool actions."""

import asyncio
import base64
from dataclasses import dataclass
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
from tempfile import NamedTemporaryFile
from typing import Awaitable, Callable, Literal
import unicodedata
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

from indus.media import DOCX, TEXT, extract_text


MAX_BYTES = 256 * 1024
FILE_COMPONENT = re.compile(r"[A-Za-z0-9._-]{1,80}")
WINDOWS_DEVICES = {"CON", "PRN", "AUX", "NUL"} | {
    prefix + str(index) for prefix in ("COM", "LPT") for index in range(1, 10)
}
BIDI_FORMAT_CONTROLS = frozenset({"LRE", "RLE", "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"})
COMMANDS = {
    "terminal.sha256": "import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())",
    "terminal.lines": "import sys; print(sum(1 for _ in sys.stdin.buffer))",
}
RESOURCE_PROBE = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "from dataclasses import asdict; from pathlib import Path; "
    "import json; from indus.hardware import probe; print(json.dumps(asdict(probe(Path.cwd()))))"
)
WINDOW_BUTTON_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class IndusUser32 {
  [DllImport("user32.dll")] public static extern IntPtr GetAncestor(IntPtr hWnd, uint flags);
  [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
  [DllImport("user32.dll", SetLastError=true)]
  public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint message, UIntPtr wParam,
    IntPtr lParam, uint flags, uint timeout, out UIntPtr result);
}
'@
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
$title = [string]$request.window_title
$name = [string]$request.control_name
$root = [System.Windows.Automation.AutomationElement]::RootElement
$windowCondition = [System.Windows.Automation.PropertyCondition]::new(
    [System.Windows.Automation.AutomationElement]::NameProperty, $title)
$windows = $root.FindAll([System.Windows.Automation.TreeScope]::Children, $windowCondition)
if ($windows.Count -ne 1) { throw 'Expected exactly one window with that title' }
$window = $windows.Item(0)
if (-not [string]::Equals($window.Current.Name, $title, [StringComparison]::Ordinal)) {
    throw 'Window title did not match exactly'
}
$windowHandle = [IntPtr]$window.Current.NativeWindowHandle
if ($windowHandle -eq [IntPtr]::Zero -or -not [IndusUser32]::IsWindowVisible($windowHandle) -or
    [IndusUser32]::IsIconic($windowHandle) -or $window.Current.IsOffscreen) {
    throw 'The approved window must be visible and not minimized'
}
$targets = $window.FindAll([System.Windows.Automation.TreeScope]::Descendants,
    [System.Windows.Automation.Condition]::TrueCondition)
$targetMatches = New-Object 'System.Collections.Generic.List[object]'
foreach ($candidate in $targets) {
    if ([string]::Equals($candidate.Current.Name, $name, [StringComparison]::Ordinal)) {
        $targetMatches.Add($candidate)
    }
}
if ($targetMatches.Count -ne 1) { throw 'Expected exactly one named button' }
$button = $targetMatches[0]
if (-not $button.Current.IsEnabled) { throw 'The named button is disabled' }
$buttonHandle = [IntPtr]$button.Current.NativeWindowHandle
if ($buttonHandle -eq [IntPtr]::Zero -or -not [IndusUser32]::IsWindow($buttonHandle) -or
    -not [IndusUser32]::IsWindowVisible($buttonHandle) -or
    [IndusUser32]::GetAncestor($buttonHandle, 2) -ne $windowHandle) {
    throw 'The named button is not a visible control in the approved window'
}
$className = $button.Current.ClassName
$nativeButton = ([string]::Equals($className, 'Button', [StringComparison]::OrdinalIgnoreCase) -or ($className.StartsWith('WindowsForms', [StringComparison]::OrdinalIgnoreCase) -and ($className -match '\.BUTTON\.')))
$isButton = $button.Current.ControlType.Equals([System.Windows.Automation.ControlType]::Button)
if (-not $nativeButton -and -not $isButton) { throw 'The named element is not an invocable button' }
$method = 'UI Automation Invoke'
$pattern = $null
try {
    $pattern = $button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
} catch {
    if (-not $nativeButton) { throw 'The button does not expose an Invoke pattern' }
}
if ($null -ne $pattern) {
    $pattern.Invoke()
} else {
    $messageResult = [UIntPtr]::Zero
    $sent = [IndusUser32]::SendMessageTimeout($buttonHandle, 0x00F5, [UIntPtr]::Zero,
        [IntPtr]::Zero, 0x0002, 3000, [ref]$messageResult)
    if ($sent -eq [IntPtr]::Zero) { throw 'The native button did not respond to BM_CLICK' }
    $method = 'Windows button message'
}
[pscustomobject]@{invoked=$true; window_title=$title; control_name=$name; method=$method} | ConvertTo-Json -Compress
"""
WINDOW_BUTTON_COMMAND = base64.b64encode(WINDOW_BUTTON_SCRIPT.encode("utf-16-le")).decode("ascii")

WINDOW_TEXT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class IndusTextUser32 {
  [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern IntPtr GetAncestor(IntPtr hWnd, uint flags);
}
'@
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
$title = [string]$request.window_title
$name = [string]$request.control_name
$text = [string]$request.content
$root = [System.Windows.Automation.AutomationElement]::RootElement
$windowCondition = [System.Windows.Automation.PropertyCondition]::new(
    [System.Windows.Automation.AutomationElement]::NameProperty, $title)
$windows = $root.FindAll([System.Windows.Automation.TreeScope]::Children, $windowCondition)
if ($windows.Count -ne 1) { throw 'Expected exactly one window with that title' }
$window = $windows.Item(0)
if (-not [string]::Equals($window.Current.Name, $title, [StringComparison]::Ordinal)) {
    throw 'Window title did not match exactly'
}
$windowHandle = [IntPtr]$window.Current.NativeWindowHandle
if ($windowHandle -eq [IntPtr]::Zero -or -not [IndusTextUser32]::IsWindowVisible($windowHandle) -or
    -not $window.Current.IsEnabled -or
    [IndusTextUser32]::IsIconic($windowHandle) -or $window.Current.IsOffscreen) {
    throw 'The approved window must be visible and not minimized'
}
$targets = $window.FindAll([System.Windows.Automation.TreeScope]::Descendants,
    [System.Windows.Automation.Condition]::TrueCondition)
$matches = New-Object 'System.Collections.Generic.List[object]'
foreach ($candidate in $targets) {
    if ([string]::Equals($candidate.Current.Name, $name, [StringComparison]::Ordinal)) {
        $matches.Add($candidate)
    }
}
if ($matches.Count -ne 1) { throw 'Expected exactly one named editable field' }
$field = $matches[0]
if (-not $field.Current.IsEnabled -or
    -not $field.Current.ControlType.Equals([System.Windows.Automation.ControlType]::Edit)) {
    throw 'The named element is not an enabled editable field'
}
if ($field.Current.IsPassword) { throw 'Password fields are not supported' }
$fieldHandle = [IntPtr]$field.Current.NativeWindowHandle
if ($field.Current.IsOffscreen -or ($fieldHandle -ne [IntPtr]::Zero -and
    (-not [IndusTextUser32]::IsWindow($fieldHandle) -or
     -not [IndusTextUser32]::IsWindowVisible($fieldHandle) -or
     [IndusTextUser32]::GetAncestor($fieldHandle, 2) -ne $windowHandle))) {
    throw 'The editable field is not a visible control in the approved window'
}
try {
    $pattern = $field.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
} catch { throw 'The editable field does not expose a Value pattern' }
if ($pattern.Current.IsReadOnly) { throw 'The editable field is read-only' }
$pattern.SetValue($text)
if (-not [string]::Equals($pattern.Current.Value, $text, [StringComparison]::Ordinal)) {
    throw 'The editable field did not retain the approved text'
}
[pscustomobject]@{set=$true; window_title=$title; control_name=$name; method='UI Automation ValuePattern'} | ConvertTo-Json -Compress
"""
WINDOW_TEXT_COMMAND = base64.b64encode(WINDOW_TEXT_SCRIPT.encode("utf-16-le")).decode("ascii")


class ToolDenied(ValueError):
    pass


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    action: str = Field(max_length=80)
    path: str = Field(default="", max_length=480)
    content: str | None = Field(default=None, max_length=MAX_BYTES)
    url: str | None = Field(default=None, max_length=2048)
    link: str | None = Field(default=None, max_length=100)
    window_title: str | None = Field(default=None, max_length=200)
    control_name: str | None = Field(default=None, max_length=120)
    display_id: str | None = Field(default=None, max_length=32)
    application_id: str | None = Field(default=None, max_length=32)


def validate_relative_path(relative: str):
    for part in relative.split("/") if relative else ():
        if (
            not FILE_COMPONENT.fullmatch(part) or part in {".", ".."} or part.endswith(".")
            or part.split(".", 1)[0].upper() in WINDOWS_DEVICES
        ):
            raise ToolDenied("Path contains an invalid workspace component")


def checked_path(root: Path, relative: str) -> Path:
    validate_relative_path(relative)
    path = root / PurePosixPath(relative)
    for candidate in (path, *path.parents):
        if candidate == root.parent:
            break
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ToolDenied("Links and reparse points are outside the workspace boundary")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ToolDenied("Path is outside the workspace")
    return path


def read_file(path: Path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES:
        raise ToolDenied("Expected a bounded regular workspace file")
    with path.open("rb") as source:
        content = source.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ToolDenied("Workspace file exceeded the size limit")
    return content


def write_file(path: Path, content: str):
    payload = content.encode("utf-8")
    if len(payload) > MAX_BYTES:
        raise ToolDenied("Workspace text exceeded the size limit")
    temp_path = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".indus-", delete=False) as output:
            temp_path = Path(output.name)
            output.write(payload)
        if path.exists():
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ToolDenied("Expected a regular workspace file")
        temp_path.replace(path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return {"bytes": len(payload)}


async def run_python(options: tuple[str, ...], payload: bytes, root: Path, description: str, *, timeout=3):
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-I", "-B", *options,
        cwd=root, env=child_environment(), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(payload), timeout=timeout)
        if process.returncode:
            raise ToolDenied(f"{description} failed")
        return output
    except TimeoutError as error:
        raise ToolDenied(f"{description} timed out") from error
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def child_environment():
    keys = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LOCALAPPDATA", "HOME",
            "USERPROFILE", "PROGRAMFILES", "PROGRAMFILES(X86)")
    return {key: os.environ[key] for key in keys if key in os.environ}


def browser_origin(url: str) -> str:
    if any(character.isspace() or ord(character) < 32 or character == "\\" for character in url):
        raise ToolDenied("Browser URL contains invalid characters")
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme == "http" and parsed.hostname and ipaddress.ip_address(parsed.hostname).is_loopback
            and "%" not in parsed.hostname and parsed.port and parsed.username is None and parsed.password is None
        ):
            return f"http://{parsed.netloc}"
    except ValueError:
        pass
    raise ToolDenied("Browser tools require an explicit loopback HTTP origin")


async def browse(request: ToolInput):
    root = Path(__file__).resolve().parents[2]
    script = root / "launchers" / "browser" / "tool-browser.mjs"
    if not script.is_file():
        script = root / "frontend" / "tool-browser.mjs"
    if not script.is_file():
        raise ToolDenied("Optional browser worker is unavailable")
    data = {
        "action": request.action, "url": request.url, "link": request.link,
        "executable": os.environ.get("INDUS_TOOL_BROWSER"),
    }
    process = await asyncio.create_subprocess_exec(
        "node", script, env=child_environment(), stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(json.dumps(data).encode()), timeout=15)
        if process.returncode or len(output) > 4 * 1024**2:
            raise ToolDenied("Browser operation did not complete")
        return json.loads(output)
    except TimeoutError as error:
        raise ToolDenied("Browser operation timed out") from error
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


async def invoke_window_button(request: ToolInput):
    if sys.platform != "win32":
        raise ToolDenied("Native button interaction requires Windows")
    process = await asyncio.create_subprocess_exec(
        "powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-WindowStyle", "Hidden",
        "-EncodedCommand", WINDOW_BUTTON_COMMAND, env=child_environment(),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    payload = json.dumps({"window_title": request.window_title, "control_name": request.control_name}).encode("utf-8")
    try:
        output, _ = await asyncio.wait_for(process.communicate(payload), timeout=8)
        if process.returncode or len(output) > 4096:
            raise ToolDenied("The approved native button could not be invoked")
        try:
            result = json.loads(output)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ToolDenied("The native interaction returned an invalid result") from error
        if (not isinstance(result, dict) or result.get("invoked") is not True
                or result.get("window_title") != request.window_title
                or result.get("control_name") != request.control_name
                or result.get("method") not in {"UI Automation Invoke", "Windows button message"}):
            raise ToolDenied("The native interaction result did not match the approved target")
        return result
    except TimeoutError as error:
        raise ToolDenied("Native button interaction timed out") from error
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


async def set_window_text(request: ToolInput):
    if sys.platform != "win32":
        raise ToolDenied("Native text entry requires Windows")
    if (not request.window_title or not request.control_name or not request.content
            or any(unicodedata.category(char) == "Cc" for value in (request.window_title, request.control_name)
                   for char in value)
            or any(unicodedata.bidirectional(char) in BIDI_FORMAT_CONTROLS
                   for value in (request.window_title, request.control_name, request.content) for char in value)
            or len(request.content.encode("utf-8")) > 16 * 1024 or "\0" in request.content
            or any(unicodedata.category(char) == "Cc" and char not in "\r\n\t"
                   for char in request.content)):
        raise ToolDenied("Native text must be nonempty visible text of at most 16 KiB")
    process = await asyncio.create_subprocess_exec(
        "powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-WindowStyle", "Hidden",
        "-EncodedCommand", WINDOW_TEXT_COMMAND, env=child_environment(),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    payload = json.dumps({"window_title": request.window_title, "control_name": request.control_name,
                          "content": request.content}).encode("utf-8")
    try:
        output, _ = await asyncio.wait_for(process.communicate(payload), timeout=8)
        if process.returncode or len(output) > 4096:
            raise ToolDenied("The approved native text could not be entered")
        try:
            result = json.loads(output)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ToolDenied("The native text operation returned an invalid result") from error
        if (not isinstance(result, dict) or result.get("set") is not True
                or result.get("window_title") != request.window_title
                or result.get("control_name") != request.control_name
                or result.get("method") != "UI Automation ValuePattern"):
            raise ToolDenied("The native text result did not match the approved target")
        return result
    except TimeoutError as error:
        raise ToolDenied("Native text entry timed out") from error
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def open_workspace(path: Path):
    # A separately authorized manual operation, never a background agent tool.
    if sys.platform == "win32":
        os.startfile(str(path), "explore")
    elif sys.platform == "linux":
        subprocess.Popen(["xdg-open", str(path)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    else:
        raise ToolDenied("Workspace opening is unavailable on this platform")
    return {"opened": True}


def launch_application(executable: Path):
    """Start one owner-allowlisted GUI executable without a shell or arguments."""
    options = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
               "stderr": subprocess.DEVNULL, "close_fds": True}
    if sys.platform != "win32":
        options["start_new_session"] = True
    process = subprocess.Popen([str(executable)], shell=False, **options)
    return {"launched": True, "process_id": process.pid}



async def list_files(request: ToolInput, root: Path):
    path = checked_path(root, request.path)
    result = []
    for scanned, entry in enumerate(path.iterdir()):
        if len(result) == 100 or scanned >= 1000:
            break
        info = entry.lstat()
        directory = stat.S_ISDIR(info.st_mode)
        if not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT and (
            directory or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
        ):
            result.append({"name": entry.name, "directory": directory})
    return {"entries": result}


async def read_text(request: ToolInput, root: Path):
    return {"text": read_file(checked_path(root, request.path)).decode("utf-8")}


async def write_text(request: ToolInput, root: Path):
    return write_file(checked_path(root, request.path), request.content)


async def run_terminal(request: ToolInput, root: Path):
    payload = read_file(checked_path(root, request.path))
    output = await run_python(("-S", "-c", COMMANDS[request.action]), payload, root, "The registered command")
    return {"stdout": output.decode("ascii").strip()}


async def run_browser(request: ToolInput, _data: Path):
    return await browse(request)


async def run_desktop(_request: ToolInput, root: Path):
    return open_workspace(root)


async def run_launch_application(_request: ToolInput, executable: Path):
    return launch_application(executable)


async def run_desktop_button(request: ToolInput, _data: Path):
    return await invoke_window_button(request)


async def run_desktop_text(request: ToolInput, _data: Path):
    return await set_window_text(request)


async def capture_desktop(_request: ToolInput, _data: Path):
    if sys.platform != "win32":
        raise ToolDenied("Primary display capture requires Windows")
    from indus.windows_capture import capture_primary_display

    return await capture_primary_display()


async def capture_selected_desktop(request: ToolInput, _data: Path):
    if sys.platform != "win32":
        raise ToolDenied("Selected display capture requires Windows")
    from indus.windows_capture import capture_selected_display

    return await capture_selected_display(request.display_id)


async def reveal_workspace_file(request: ToolInput, root: Path):
    path = checked_path(root, request.path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ToolDenied("Choose a regular workspace file")
    script = Path(__file__).with_name("windows_desktop.py")
    await run_python((str(script),), str(path).encode("utf-8"), root, "Explorer selection", timeout=8)
    return {"selected": True}


async def copy_workspace_text(request: ToolInput, root: Path):
    if sys.platform != "win32":
        raise ToolDenied("Native clipboard writing requires Windows")
    path = checked_path(root, request.path)
    payload = read_file(path)
    if not payload or len(payload) > 32 * 1024 or b"\x00" in payload:
        raise ToolDenied("Choose a nonempty UTF-8 text file of at most 32 KiB")
    try:
        payload.decode("utf-8")
    except UnicodeError:
        raise ToolDenied("Choose a UTF-8 text file") from None
    script = Path(__file__).with_name("windows_clipboard.py")
    await run_python((str(script),), payload, root, "The local clipboard write")
    return {"copied_bytes": len(payload)}


DOCUMENT_TYPES = {".txt": TEXT, ".md": "text/markdown", ".docx": DOCX}


async def extract_document(request: ToolInput, root: Path):
    path = checked_path(root, request.path)
    return {"text": extract_text(read_file(path), DOCUMENT_TYPES[path.suffix.lower()])}


async def system_resources(_request: ToolInput, data: Path):
    source = str(Path(__file__).resolve().parents[1])
    output = await run_python(("-c", RESOURCE_PROBE, source), b"", data, "The resource probe")
    return {"hardware": json.loads(output)}


@dataclass(frozen=True)
class Tool:
    execute: Callable[[ToolInput, Path], Awaitable[dict]]
    description: str
    workspace: bool = False
    path: Literal["none", "optional", "required"] = "none"
    content: bool = False
    browser: bool = False
    link: bool = False
    window_control: bool = False
    window_text: bool = False
    display_selection: bool = False
    application: bool = False
    suffixes: frozenset[str] = frozenset()
    owner_required: bool = False
    platform: str | None = None

    def preview(self, request: ToolInput):
        if self.path == "required" and not request.path:
            raise ToolDenied("A workspace file is required")
        if self.path == "none" and request.path:
            raise ToolDenied("This tool does not accept a workspace path")
        validate_relative_path(request.path)
        if self.suffixes and PurePosixPath(request.path).suffix.lower() not in self.suffixes:
            raise ToolDenied("Choose a UTF-8 text, Markdown or DOCX file")
        if (self.content or self.window_text) != (request.content is not None):
            raise ToolDenied("Supply text content only for an operation that requires it")
        if self.browser != bool(request.url) or self.link != bool(request.link):
            raise ToolDenied("Supply only the URL and link text required by this operation")
        if self.window_control != bool(request.window_title) or self.window_control != bool(request.control_name):
            raise ToolDenied("Supply only the exact window title and control name required by this operation")
        if self.window_control and (request.window_title.isspace() or request.control_name.isspace()
                                    or any(unicodedata.category(char) == "Cc"
                                           for value in (request.window_title, request.control_name)
                                           for char in value)
                                    or any(unicodedata.bidirectional(char) in BIDI_FORMAT_CONTROLS
                                           for value in (request.window_title, request.control_name)
                                           for char in value)):
            raise ToolDenied("Native window and control names must be visible text without control characters")
        if self.display_selection != bool(request.display_id):
            raise ToolDenied("Supply a connected display identifier only for selected display capture")
        if self.application != bool(request.application_id):
            raise ToolDenied("Supply an application ID only for an application launch")
        if request.application_id and not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", request.application_id):
            raise ToolDenied("Application ID is invalid")
        if request.display_id and not re.fullmatch(r"\\\\\.\\DISPLAY[1-9][0-9]*", request.display_id):
            raise ToolDenied("Choose a Windows display identifier such as \\\\.\\DISPLAY1")

        details = {"action": request.action, "description": self.description}
        if self.workspace:
            details["path"] = request.path or "."
        if request.url:
            details["url"] = request.url
        if request.link:
            details["link"] = request.link
        if request.window_title:
            details["window_title"] = request.window_title
        if request.display_id:
            details["display_id"] = request.display_id
        if request.application_id:
            details["application_id"] = request.application_id
        if request.control_name:
            details["control_name"] = request.control_name
        if request.content is not None:
            try:
                size = len(request.content.encode("utf-8"))
            except UnicodeError as error:
                raise ToolDenied("Text content must be valid UTF-8") from error
            if self.window_text:
                if (not request.content or size > 16 * 1024 or "\0" in request.content
                        or any(unicodedata.category(char) == "Cc" and char not in "\r\n\t"
                               for char in request.content)
                        or any(unicodedata.bidirectional(char) in BIDI_FORMAT_CONTROLS
                               for char in request.content)):
                    raise ToolDenied("Native text must be nonempty visible text of at most 16 KiB")
                details["text"] = request.content
                details["content_bytes"] = size
            else:
                if size > MAX_BYTES:
                    raise ToolDenied("Workspace text exceeded the size limit")
                details["content_bytes"] = size
        return details


TOOLS = {
    "files.list": Tool(list_files, "List bounded entries in a project directory.", workspace=True, path="optional"),
    "files.read": Tool(read_text, "Read a UTF-8 workspace file.", workspace=True, path="required"),
    "files.write": Tool(write_text, "Create or replace a UTF-8 workspace file.", workspace=True, path="required", content=True),
    "terminal.sha256": Tool(run_terminal, "Compute the SHA-256 of a workspace file.", workspace=True, path="required"),
    "terminal.lines": Tool(run_terminal, "Count lines in a workspace file.", workspace=True, path="required"),
    "browser.inspect": Tool(run_browser, "Read a page at the approved loopback origin.", browser=True),
    "browser.follow": Tool(run_browser, "Follow one named link at the approved loopback origin.", browser=True, link=True),
    "browser.click": Tool(run_browser, "Click one exactly named button at the approved loopback origin; the page may change.", browser=True, link=True),
    "browser.screenshot": Tool(run_browser, "Capture the viewport of a page at the approved loopback origin.", browser=True),
    "desktop.invoke_button": Tool(run_desktop_button,
                                   "Invoke one exactly named button in an owner-approved window; the app may change.",
                                   window_control=True, owner_required=True, platform="win32"),
    "desktop.set_text": Tool(run_desktop_text,
                              "Set text in one exactly named editable field in an owner-approved window.",
                              window_control=True, window_text=True, owner_required=True, platform="win32"),
    "desktop.open_workspace": Tool(run_desktop, "Open the project root in the native file manager.", workspace=True),
    "desktop.launch_application": Tool(run_launch_application,
                                        "Launch one project-allowlisted executable with owner approval.",
                                        application=True, owner_required=True),
    "desktop.screenshot": Tool(capture_desktop,
                                "Capture the full primary display as a bounded image for local review.",
                                owner_required=True, platform="win32"),
    "desktop.screenshot_display": Tool(capture_selected_desktop,
                                       "Capture one explicitly selected, currently connected display for local review.",
                                       display_selection=True, owner_required=True, platform="win32"),
    "desktop.reveal_file": Tool(reveal_workspace_file, "Select this workspace file in Windows Explorer.",
                                workspace=True, path="required", owner_required=True, platform="win32"),
    "clipboard.copy_file": Tool(copy_workspace_text, "Replace the Windows clipboard with this workspace file's text.",
                                workspace=True, path="required", owner_required=True, platform="win32"),
    "document.extract": Tool(extract_document, "Extract text from a workspace document.", workspace=True, path="required",
                             suffixes=frozenset(DOCUMENT_TYPES)),
    "diagnostics.resources": Tool(system_resources, "Read host hardware and available resources."),
}
