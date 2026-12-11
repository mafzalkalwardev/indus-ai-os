"""Relocatable SSD layout and INDUS root resolution."""

from __future__ import annotations

import os
from pathlib import Path

SSD_LAYOUT = (
    "app",
    "toolchains/python",
    "toolchains/git",
    "toolchains/node",
    "toolchains/llama-cpp-cuda",
    "toolchains/llama-cpp-cpu",
    "toolchains/wheelhouse",
    "models/coding",
    "models/chat",
    "models/fallback",
    "data/knowledge",
    "data/experience",
    "data/recovery",
    "data/backups",
    "workspaces",
    "snapshots",
    "launchers",
    "docs",
    "worker",
)


def resolve_indus_root(start: Path | None = None) -> Path:
    """Resolve relocatable root across drive-letter changes.

    Order: INDUS_ROOT env → INDUS_SSD_ROOT/app → walk parents for pyproject+backend/indus.
    """
    env = os.environ.get("INDUS_ROOT")
    if env:
        path = Path(env).expanduser().resolve()
        if (path / "backend" / "indus").is_dir():
            return path
        raise FileNotFoundError(f"INDUS_ROOT does not look like an INDUS app tree: {path}")

    ssd = os.environ.get("INDUS_SSD_ROOT")
    if ssd:
        app = Path(ssd).expanduser().resolve() / "app"
        if (app / "backend" / "indus").is_dir():
            return app

    here = (start or Path.cwd()).resolve()
    for candidate in [here, *here.parents]:
        if (candidate / "backend" / "indus").is_dir() and (candidate / "pyproject.toml").is_file():
            return candidate
        # Launcher living under deploy/ssd/launchers → ../../app
        app = candidate / "app"
        if (app / "backend" / "indus").is_dir() and (app / "pyproject.toml").is_file():
            return app
    raise FileNotFoundError("Cannot resolve INDUS root; set INDUS_ROOT or run from the app tree")


def build_ssd_skeleton(ssd_root: Path) -> list[str]:
    created: list[str] = []
    ssd_root = Path(ssd_root)
    for relative in SSD_LAYOUT:
        path = ssd_root / relative
        path.mkdir(parents=True, exist_ok=True)
        created.append(str(path))
    readme = ssd_root / "README_DEPLOY.txt"
    if not readme.exists():
        readme.write_text(
            "INDUS portable SSD root.\n"
            "Set INDUS_SSD_ROOT to this directory.\n"
            "Application lives in app\\.\n"
            "Do not format disks from INDUS automation.\n"
            "Continuation package remains unapproved until owner authorization.\n",
            encoding="utf-8",
        )
    return created


def find_portable_python(ssd_root: Path | None, app_root: Path) -> Path | None:
    candidates = []
    if ssd_root:
        candidates.append(Path(ssd_root) / "toolchains" / "python" / "python.exe")
    candidates.append(app_root / "toolchains" / "python" / "python.exe")
    candidates.append(app_root / ".venv" / "Scripts" / "python.exe")
    env = os.environ.get("INDUS_PYTHON")
    if env:
        candidates.insert(0, Path(env))
    for path in candidates:
        if path.is_file():
            return path.resolve()
    return None


def find_llama_server(ssd_root: Path | None, *, prefer_cuda: bool = True) -> Path | None:
    if not ssd_root:
        return None
    order = ["llama-cpp-cuda", "llama-cpp-cpu"] if prefer_cuda else ["llama-cpp-cpu", "llama-cpp-cuda"]
    names = ("llama-server.exe", "server.exe", "llama-server")
    for folder in order:
        base = Path(ssd_root) / "toolchains" / folder
        if not base.is_dir():
            continue
        for name in names:
            direct = base / name
            if direct.is_file():
                return direct.resolve()
            matches = list(base.rglob(name))
            if matches:
                return matches[0].resolve()
    return None
