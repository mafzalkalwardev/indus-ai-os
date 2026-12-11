"""Owner-approved dispatch and audit for registered local tools."""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
import json
import math
from pathlib import Path
import re
import secrets
import stat
import sys
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from indus.tool_providers import TOOLS, ToolDenied, ToolInput, browser_origin, checked_path

PROJECT = r"^[A-Za-z0-9_-]{1,80}$"
ACTIONS = frozenset(TOOLS)
APPROVAL_SECONDS = 60
AUDIT_WINDOW = 256 * 1024


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    enabled: bool = False
    projects: dict[str, list[str]] = Field(default_factory=dict, max_length=128)
    browser_origins: dict[str, list[str]] = Field(default_factory=dict, max_length=128)
    desktop_windows: dict[str, list[str]] = Field(default_factory=dict, max_length=128)
    applications: dict[str, dict[str, str]] = Field(default_factory=dict, max_length=128)

    @model_validator(mode="after")
    def validate_applications(self):
        for project, applications in self.applications.items():
            if not re.fullmatch(PROJECT, project) or len(applications) > 32:
                raise ValueError("Application allowlist is invalid")
            for identifier, executable in applications.items():
                if (not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", identifier)
                        or not executable or len(executable) > 1024
                        or any(ord(char) < 32 for char in executable)
                        or not Path(executable).is_absolute()
                        or any(part in {".", ".."} for part in Path(executable).parts)):
                    raise ValueError("Application allowlist is invalid")
        return self


@dataclass(frozen=True)
class ToolApproval:
    project: str
    request: ToolInput
    preview: dict[str, str | int]
    expires: float
    session: bytes | None


class AuditEvent(BaseModel):
    at: datetime
    project: str
    action: str
    result: Literal["denied", "proposed", "started", "succeeded", "failed", "cancelled", "discarded"]


def read_policy(home: Path):
    path = home / "config" / "tool-policy.json"
    try:
        return Policy.model_validate_json(path.read_bytes())
    except FileNotFoundError:
        return Policy()
    except (OSError, ValueError) as error:
        raise ToolDenied("Tool policy is invalid") from error


class ToolBroker:
    def __init__(self, home: Path, data: Path):
        self.home = home
        self.workspaces = data / "workspaces"
        self.audit = data / "tool-audit.jsonl"
        self.pending: dict[str, ToolApproval] = {}
        self.running: asyncio.Task | None = None
        self.stopped = False

    def log(self, project: str, action: str, result: str):
        record = {"at": datetime.now(UTC).isoformat(), "project": project,
                  "action": action if action in ACTIONS else "unknown", "result": result}
        with self.audit_path().open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=True) + "\n")

    def audit_path(self):
        path = checked_path(self.audit.parent, self.audit.name)
        if path.exists():
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ToolDenied("Audit log must be a private regular file")
        return path

    def history(self, project: str, limit: int):
        try:
            with self.audit_path().open("rb") as stream:
                end = stream.seek(0, 2)
                start = max(0, end - AUDIT_WINDOW)
                stream.seek(start)
                tail = stream.read(end - start)
        except FileNotFoundError:
            return []
        # A bounded read can begin in the middle of an event. The final part
        # can be incomplete after an interrupted append.
        if start:
            _, _, tail = tail.partition(b"\n")
        events = []
        for line in reversed(tail.split(b"\n")[:-1]):
            try:
                event = AuditEvent.model_validate_json(line)
            except ValueError:
                continue
            if event.project == project and (event.action in ACTIONS or event.action == "unknown"):
                events.append(event.model_dump(exclude={"project"}))
                if len(events) == limit:
                    break
        return events

    def permitted(self, project: str, session: bytes | None = None):
        policy = read_policy(self.home)
        if self.stopped or not policy.enabled or not re.fullmatch(PROJECT, project):
            return []
        return sorted(name for name in set(policy.projects.get(project, [])) & ACTIONS
                      if TOOLS[name].platform in {None, sys.platform}
                      and (not TOOLS[name].owner_required or session is not None))

    def prepare(self, project: str, request: ToolInput, session: bytes | None = None):
        try:
            if request.action not in self.permitted(project, session):
                raise ToolDenied("Tool is not permitted for this project")
            preview = TOOLS[request.action].preview(request)
            self.check_browser(project, request)
            self.check_desktop(project, request)
            executable = self.check_application(project, request)
            if executable is not None:
                preview["executable"] = str(executable)
        except ToolDenied:
            self.log(project, request.action, "denied")
            raise
        now = time.monotonic()
        self.pending = {key: value for key, value in self.pending.items()
                        if value.expires > now and value.session == session}
        if len(self.pending) >= 16:
            raise ToolDenied("Too many pending approvals")
        token = secrets.token_urlsafe(24)
        self.log(project, request.action, "proposed")
        self.pending[token] = ToolApproval(project, request, preview, now + APPROVAL_SECONDS, session)
        return token, preview

    def stop(self):
        self.stopped = True
        self.pending.clear()
        if self.running:
            self.running.cancel()

    def pending_reviews(self, project: str, session: bytes):
        allowed = self.permitted(project, session)
        now = time.monotonic()
        self.pending = {token: approval for token, approval in self.pending.items() if approval.expires > now}
        return [
            {"token": token, "expires_in_seconds": math.ceil(approval.expires - now),
             "preview": approval.preview}
            for token, approval in self.pending.items()
            if approval.project == project and approval.session == session and approval.request.action in allowed
        ]

    def check_browser(self, project: str, request: ToolInput):
        if not TOOLS[request.action].browser:
            return
        if browser_origin(request.url) not in read_policy(self.home).browser_origins.get(project, []):
            raise ToolDenied("The browser origin is not approved for this project")

    def check_desktop(self, project: str, request: ToolInput):
        if TOOLS[request.action].window_control and request.window_title not in read_policy(self.home).desktop_windows.get(project, []):
            raise ToolDenied("The native window is not approved for this project")

    def check_application(self, project: str, request: ToolInput):
        if not TOOLS[request.action].application:
            return None
        applications = read_policy(self.home).applications.get(project, {})
        raw_path = applications.get(request.application_id)
        if raw_path is None:
            raise ToolDenied("The application is not allowlisted for this project")
        path = Path(raw_path)
        reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        try:
            for candidate in (path, *path.parents):
                info = candidate.lstat()
                if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & reparse:
                    raise ToolDenied("Application paths cannot contain links or reparse points")
                if candidate == Path(candidate.anchor):
                    break
            info = path.lstat()
        except OSError as error:
            raise ToolDenied("The allowlisted application is unavailable") from error
        if not stat.S_ISREG(info.st_mode):
            raise ToolDenied("The allowlisted application must be a regular file")
        if sys.platform == "win32":
            if path.suffix.lower() != ".exe":
                raise ToolDenied("Windows application launch requires an .exe file")
        elif sys.platform == "linux":
            import os
            if not os.access(path, os.X_OK):
                raise ToolDenied("The allowlisted Linux application is not executable")
        else:
            raise ToolDenied("Application launch is unavailable on this platform")
        return path.resolve(strict=True)

    def take(self, project: str, token: str, session: bytes | None):
        approval = self.pending.get(token)
        if (approval is None or approval.project != project or approval.session != session
                or approval.expires <= time.monotonic()):
            raise ToolDenied("Approval is invalid or expired")
        del self.pending[token]
        return approval.request

    def discard(self, project: str, token: str, session: bytes | None):
        request = self.take(project, token, session)
        self.log(project, request.action, "discarded")

    async def execute(self, project: str, token: str, session: bytes | None = None):
        if self.running is not None:
            raise ToolDenied("A tool is already running")
        approval = self.pending.get(token)
        request = self.take(project, token, session)
        if request.action not in self.permitted(project, session):
            self.log(project, request.action, "denied")
            raise ToolDenied("Tool is no longer permitted")
        self.log(project, request.action, "started")
        self.running = asyncio.create_task(self.run(project, request, approval.preview))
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

    async def run(self, project: str, request: ToolInput, approved_preview=None):
        tool = TOOLS[request.action]
        self.check_browser(project, request)
        self.check_desktop(project, request)
        executable = self.check_application(project, request)
        if executable is not None and str(executable) != (approved_preview or {}).get("executable"):
            raise ToolDenied("The allowlisted application changed after approval")
        root = None
        if tool.workspace:
            root = checked_path(self.workspaces, project)
            root.mkdir(parents=True, exist_ok=True)
            if not any(child.name == project for child in self.workspaces.iterdir()):
                raise ToolDenied("Workspace directory name does not match the project ID")
        return await tool.execute(request, executable or root or self.workspaces.parent)
