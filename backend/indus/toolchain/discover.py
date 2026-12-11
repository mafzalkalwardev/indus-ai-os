"""Discover host and portable toolchain availability without downloading."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import os
from pathlib import Path
import platform
import shutil
import sys

from indus.toolchain.manifest import ToolRecord, ToolchainManifest, default_manifest
from indus.toolchain.paths import expand_portable, normalize_root
from indus.toolchain.verify import VerificationResult, verify_tool


HOST_NAMES = {
    "python": ("python", "python3", sys.executable),
    "pip": ("pip", "pip3"),
    "nodejs": ("node",),
    "npm": ("npm",),
    "git": ("git",),
    "cmake": ("cmake",),
    "gcc": ("gcc",),
    "rustc": ("rustc",),
    "cargo": ("cargo",),
    "ffmpeg": ("ffmpeg",),
    "pytest": ("pytest",),
    "llama-cpp-cpu": ("llama-server", "llama-server.exe"),
    "llama-cpp-cuda": ("llama-server", "llama-server.exe"),
}


@dataclass
class ToolStatus:
    name: str
    present: bool
    source: str  # portable | host | missing | skipped
    path: str | None
    version_hint: str | None
    verification: dict | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ToolchainReport:
    root: str
    platform: str
    architecture: str
    tools: list[ToolStatus]
    missing_required: list[str]
    live_verified: bool

    def to_dict(self) -> dict:
        return {
            "root": self.root,
            "platform": self.platform,
            "architecture": self.architecture,
            "tools": [tool.to_dict() for tool in self.tools],
            "missing_required": self.missing_required,
            "live_verified": self.live_verified,
        }


def _portable_candidate(record: ToolRecord, root: Path) -> Path | None:
    if record.install_location in {"host", ""}:
        return None
    base = expand_portable(record.install_location, root)
    names = {
        "python": ("python.exe", "python"),
        "pip": ("pip.exe", "pip", "python.exe"),
        "nodejs": ("node.exe", "node"),
        "npm": ("npm.cmd", "npm"),
        "git": ("git.exe", "git"),
        "cmake": ("cmake.exe", "cmake"),
        "gcc": ("gcc.exe", "gcc"),
        "rustc": ("rustc.exe", "rustc"),
        "cargo": ("cargo.exe", "cargo"),
        "ffmpeg": ("ffmpeg.exe", "ffmpeg"),
        "pytest": ("pytest.exe", "pytest"),
        "llama-cpp-cpu": ("llama-server.exe", "llama-server"),
        "llama-cpp-cuda": ("llama-server.exe", "llama-server"),
        "docs-offline": (),
        "wheelhouse": (),
        "msvc-build-tools": (),
    }
    if record.name in {"docs-offline", "wheelhouse"}:
        return base if base.exists() else None
    for name in names.get(record.name, ()):
        candidate = base / name
        if candidate.is_file():
            return candidate
        # Also check Scripts/bin subdirs common to portable layouts.
        for sub in ("Scripts", "bin", "cmd"):
            nested = base / sub / name
            if nested.is_file():
                return nested
    return base if base.exists() else None


def _host_candidate(record: ToolRecord) -> Path | None:
    if record.name == "python":
        return Path(sys.executable)
    if record.name == "pip":
        # Prefer `python -m pip` presence via executable sibling.
        return Path(sys.executable)
    if record.name == "pytest":
        located = shutil.which("pytest")
        return Path(located) if located else None
    if record.name == "msvc-build-tools":
        vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / (
            "Microsoft Visual Studio/Installer/vswhere.exe"
        )
        return vswhere if vswhere.is_file() else None
    for name in HOST_NAMES.get(record.name, ()):
        if name == sys.executable:
            return Path(name)
        located = shutil.which(name)
        if located:
            return Path(located)
    return None


def discover_toolchain(
    root: Path,
    *,
    manifest: ToolchainManifest | None = None,
    prefer_portable: bool = True,
    run_health: bool = True,
    allow_live: bool = True,
) -> ToolchainReport:
    root = normalize_root(root)
    manifest = manifest or default_manifest()
    system = platform.system()
    arch = platform.machine()
    statuses: list[ToolStatus] = []
    missing_required: list[str] = []
    live = False

    for record in manifest.tools:
        if system not in record.operating_systems and "any" not in record.architecture:
            # Still allow docs-like tools with any arch.
            if system not in record.operating_systems:
                statuses.append(
                    ToolStatus(
                        record.name,
                        False,
                        "skipped",
                        None,
                        record.version,
                        notes=[f"Not applicable on {system}"],
                    )
                )
                continue

        portable = _portable_candidate(record, root) if prefer_portable else None
        host = _host_candidate(record) if allow_live else None
        chosen: Path | None = None
        source = "missing"
        if portable is not None and (portable.is_file() or portable.is_dir()):
            chosen, source = portable, "portable"
        elif host is not None:
            chosen, source = host, "host"

        verification: VerificationResult | None = None
        version_hint = record.version
        notes: list[str] = []
        if chosen is None:
            if not record.optional:
                missing_required.append(record.name)
            notes.append("Not found in portable root or host PATH")
        elif run_health and record.health_command and chosen.is_file() and allow_live:
            verification = verify_tool(record, chosen)
            live = live or verification.ran
            if verification.ok and verification.output:
                version_hint = verification.output.splitlines()[0][:200]
            elif not verification.ok:
                notes.append(verification.error or "health check failed")
        elif record.name in {"docs-offline", "wheelhouse"} and chosen is not None:
            notes.append("Directory present; content integrity checked separately")

        statuses.append(
            ToolStatus(
                name=record.name,
                present=chosen is not None,
                source=source,
                path=str(chosen) if chosen else None,
                version_hint=version_hint,
                verification=verification.to_dict() if verification else None,
                notes=notes,
            )
        )

    return ToolchainReport(
        root=str(root),
        platform=system,
        architecture=arch,
        tools=statuses,
        missing_required=missing_required,
        live_verified=live,
    )
