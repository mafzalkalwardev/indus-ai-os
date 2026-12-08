"""Local, allowlisted tools backed by an owner-controlled policy."""

import asyncio
from datetime import UTC, datetime
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import stat
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field


PROJECT = r"^[A-Za-z0-9_-]{1,80}$"
MAX_BYTES = 256 * 1024
BROWSER_ACTIONS = frozenset({"browser.inspect", "browser.follow", "browser.screenshot"})
ACTIONS = BROWSER_ACTIONS | {
    "files.list", "files.read", "files.write", "terminal.sha256", "terminal.lines", "desktop.open_workspace",
}
FILE_COMPONENT = re.compile(r"[A-Za-z0-9._-]{1,80}")
WINDOWS_DEVICES = {"CON", "PRN", "AUX", "NUL"} | {
    prefix + str(index) for prefix in ("COM", "LPT") for index in range(1, 10)
}
COMMANDS = {
    "terminal.sha256": "import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())",
    "terminal.lines": "import sys; print(sum(1 for _ in sys.stdin.buffer))",
}


class ToolDenied(ValueError):
    pass


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    enabled: bool = False
    projects: dict[str, list[str]] = Field(default_factory=dict, max_length=128)
    browser_origins: dict[str, list[str]] = Field(default_factory=dict, max_length=128)


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(max_length=80)
    path: str = Field(default="", max_length=480)
    content: str | None = Field(default=None, max_length=MAX_BYTES)
    url: str | None = Field(default=None, max_length=2048)
    link: str | None = Field(default=None, max_length=100)


def read_policy(home: Path):
    path = home / "config" / "tool-policy.json"
    try:
        return Policy.model_validate_json(path.read_bytes())
    except FileNotFoundError:
        return Policy()
    except (OSError, ValueError) as error:
        raise ToolDenied("Tool policy is invalid") from error


def checked_path(root: Path, relative: str) -> Path:
    if not relative:
        return root
    parts = relative.split("/")
    for part in parts:
        if (
            not FILE_COMPONENT.fullmatch(part) or part in {".", ".."} or part.endswith(".")
            or part.split(".", 1)[0].upper() in WINDOWS_DEVICES
        ):
            raise ToolDenied("Path contains an invalid workspace component")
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


async def terminal(action: str, payload: bytes, root: Path):
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-I", "-S", "-c", COMMANDS[action],
        cwd=root, env=child_environment(), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(payload), timeout=3)
        if process.returncode:
            raise ToolDenied("The registered command failed")
        return {"stdout": output.decode("ascii").strip()}
    except TimeoutError as error:
        raise ToolDenied("The registered command timed out") from error
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def child_environment():
    keys = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LOCALAPPDATA", "HOME",
            "USERPROFILE", "PROGRAMFILES", "PROGRAMFILES(X86)")
    return {key: os.environ[key] for key in keys if key in os.environ}


def browser_origin(url: str) -> str:
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme == "http" and parsed.hostname and ipaddress.ip_address(parsed.hostname).is_loopback
            and parsed.port and parsed.username is None and parsed.password is None
        ):
            return f"http://{parsed.netloc}"
    except ValueError:
        pass
    raise ToolDenied("Browser tools require an explicit loopback HTTP origin")


async def browse(request: ToolInput):
    script = Path(__file__).resolve().parents[2] / "frontend" / "tool-browser.mjs"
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


class ToolBroker:
    def __init__(self, home: Path, data: Path):
        self.home = home
        self.workspaces = data / "workspaces"
        self.audit = data / "tool-audit.jsonl"
        self.pending: dict[str, tuple[str, ToolInput, float]] = {}
        self.running: asyncio.Task | None = None
        self.stopped = False

    def log(self, project: str, action: str, result: str):
        record = {"at": datetime.now(UTC).isoformat(), "project": project,
                  "action": action if action in ACTIONS else "unknown", "result": result}
        path = checked_path(self.audit.parent, self.audit.name)
        if path.exists() and path.stat().st_nlink != 1:
            raise ToolDenied("Audit log must be a private regular file")
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=True) + "\n")

    def permitted(self, project: str):
        policy = read_policy(self.home)
        if self.stopped or not policy.enabled or not re.fullmatch(PROJECT, project):
            return []
        return sorted(set(policy.projects.get(project, [])) & ACTIONS)

    def prepare(self, project: str, request: ToolInput):
        if request.action not in self.permitted(project):
            self.log(project, request.action, "denied")
            raise ToolDenied("Tool is not permitted for this project")
        if request.action not in BROWSER_ACTIONS | {"files.list", "desktop.open_workspace"} and not request.path:
            raise ToolDenied("A workspace file is required")
        if (request.action == "files.write") != (request.content is not None):
            raise ToolDenied("Only file writes accept text content")
        self.check_browser(project, request)
        expires = time.monotonic()
        self.pending = {key: value for key, value in self.pending.items() if value[2] > expires}
        if len(self.pending) >= 16:
            raise ToolDenied("Too many pending approvals")
        token = secrets.token_urlsafe(24)
        self.pending[token] = project, request, expires + 60
        self.log(project, request.action, "proposed")
        return token

    def stop(self):
        self.stopped = True
        self.pending.clear()
        if self.running:
            self.running.cancel()

    def check_browser(self, project: str, request: ToolInput):
        if request.action not in BROWSER_ACTIONS:
            if request.url or request.link:
                raise ToolDenied("Browser fields are unavailable on this tool")
            return
        if not request.url or request.path or (request.action == "browser.follow" and not request.link):
            raise ToolDenied("The browser tool requires an approved URL and applicable link text")
        if browser_origin(request.url) not in read_policy(self.home).browser_origins.get(project, []):
            raise ToolDenied("The browser origin is not approved for this project")

    async def execute(self, project: str, token: str):
        if self.running is not None:
            raise ToolDenied("A tool is already running")
        approval = self.pending.get(token)
        if not approval or approval[0] != project or approval[2] <= time.monotonic():
            raise ToolDenied("Approval is invalid or expired")
        del self.pending[token]
        request = approval[1]
        if request.action not in self.permitted(project):
            self.log(project, request.action, "denied")
            raise ToolDenied("Tool is no longer permitted")
        self.log(project, request.action, "started")
        self.running = asyncio.create_task(self.run(project, request))
        try:
            result = await self.running
            self.log(project, request.action, "succeeded")
            return result
        except asyncio.CancelledError:
            self.log(project, request.action, "cancelled")
            if self.stopped:
                raise ToolDenied("Tool execution was stopped") from None
            raise
        except (OSError, ValueError, RuntimeError):
            self.log(project, request.action, "failed")
            raise
        finally:
            self.running = None

    async def run(self, project: str, request: ToolInput):
        if request.action in BROWSER_ACTIONS:
            self.check_browser(project, request)
            return await browse(request)
        if self.workspaces.is_symlink() or self.workspaces.is_junction():
            raise ToolDenied("The workspace root cannot be a link")
        root = checked_path(self.workspaces, project)
        root.mkdir(parents=True, exist_ok=True)
        path = checked_path(root, request.path)
        if request.action == "desktop.open_workspace":
            if request.path:
                raise ToolDenied("Only the project workspace root can be opened")
            return open_workspace(root)
        if request.action == "files.list":
            result = []
            for scanned, entry in enumerate(path.iterdir()):
                if len(result) == 100 or scanned >= 1000:
                    break
                info = entry.lstat()
                if stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode):
                    result.append({"name": entry.name, "directory": stat.S_ISDIR(info.st_mode)})
            return {"entries": result}
        if request.action == "files.write":
            return write_file(path, request.content)
        payload = read_file(path)
        if request.action == "files.read":
            return {"text": payload.decode("utf-8")}
        return await terminal(request.action, payload, root)
