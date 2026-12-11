"""Evidence recording and Git checkpoint helpers for autodev."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess
from typing import Any


@dataclass
class EvidenceBundle:
    objective: str
    started_at: str
    finished_at: str | None = None
    steps: list[dict[str, Any]] = field(default_factory=list)
    commit: str | None = None
    success: bool = False
    live_model: bool = False
    notes: list[str] = field(default_factory=list)

    def add(self, name: str, **payload: Any) -> None:
        self.steps.append({"at": datetime.now(UTC).isoformat(), "name": name, **payload})

    def to_dict(self) -> dict:
        return asdict(self)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")


def git_available(cwd: Path) -> bool:
    try:
        result = subprocess.run(
            ["git", "--version"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def ensure_git_repo(cwd: Path) -> None:
    if (cwd / ".git").exists():
        return
    subprocess.run(
        ["git", "init"],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def git_commit_all(cwd: Path, message: str) -> str:
    ensure_git_repo(cwd)
    subprocess.run(
        ["git", "add", "-A"],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    # Disposable identity for fixture repos only.
    subprocess.run(
        ["git", "-c", "user.name=INDUS Autodev", "-c", "user.email=autodev@indus.local",
         "commit", "-m", message, "--allow-empty"],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return sha.stdout.strip()


def git_diff_stat(cwd: Path) -> str:
    result = subprocess.run(
        ["git", "diff", "--stat", "HEAD"],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return (result.stdout or "")[:4000]
