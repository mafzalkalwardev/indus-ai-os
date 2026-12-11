"""Paths excluded from repository intelligence indexing."""

from __future__ import annotations

from pathlib import PurePosixPath

EXCLUDED_DIR_NAMES = frozenset({
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "dist",
    "build",
    "runtime-data",
    "workspaces",
    "secrets",
    "backups",
    "models",
    "wheelhouse",
    ".tox",
    "egg-info",
})

EXCLUDED_FILE_SUFFIXES = frozenset({
    ".gguf",
    ".safetensors",
    ".bin",
    ".pt",
    ".onnx",
    ".sqlite",
    ".sqlite3",
    ".db",
    ".log",
    ".pyc",
    ".pyo",
    ".dll",
    ".exe",
    ".so",
    ".dylib",
})

EXCLUDED_FILE_NAMES = frozenset({
    "owner-auth.json",
    "credential-vault.json",
    "runtime.lock",
    "tool-audit.jsonl",
    ".env",
})

SENSITIVE_NAME_PARTS = ("secret", "credential", "password", "token", "private")


def is_excluded_dir(name: str) -> bool:
    lowered = name.casefold()
    return lowered in EXCLUDED_DIR_NAMES or lowered.endswith(".egg-info")


def is_excluded_file(relative: str) -> bool:
    path = PurePosixPath(relative)
    name = path.name.casefold()
    if name in {item.casefold() for item in EXCLUDED_FILE_NAMES}:
        return True
    if path.suffix.casefold() in EXCLUDED_FILE_SUFFIXES:
        return True
    if name.startswith(".env"):
        return True
    return any(part in name for part in SENSITIVE_NAME_PARTS)
