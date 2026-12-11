"""Relocatable path helpers for changing drive letters and portable roots."""

from __future__ import annotations

from pathlib import Path, PurePath
import re


INDUS_ROOT_TOKEN = "{INDUS_ROOT}"


def normalize_root(root: Path) -> Path:
    return root.expanduser().resolve()


def expand_portable(template: str, root: Path) -> Path:
    text = template.replace(INDUS_ROOT_TOKEN, str(normalize_root(root)))
    return Path(text)


def relativize_to_root(path: Path, root: Path) -> str:
    resolved = path.resolve()
    base = normalize_root(root)
    try:
        relative = resolved.relative_to(base)
    except ValueError:
        return str(resolved)
    return relative.as_posix()


def rewrite_drive(path: Path, new_drive: str) -> Path:
    """Rewrite a Windows drive letter while keeping the remainder intact."""
    text = str(path)
    match = re.match(r"^([A-Za-z]):([\\/].*)$", text)
    if not match:
        return path
    drive = new_drive.rstrip(":\\/")
    return Path(f"{drive}:{match.group(2)}")


def same_tree_after_move(old_root: Path, new_root: Path, relative: str) -> tuple[Path, Path]:
    """Map a relative portable path across two roots (simulates SSD move)."""
    rel = PurePath(relative)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError("Relative portable path required")
    return old_root / rel, new_root / rel
