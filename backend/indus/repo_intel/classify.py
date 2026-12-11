"""File language and role classification."""

from __future__ import annotations

from pathlib import PurePosixPath

LANGUAGE_BY_SUFFIX = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".jsx": "javascript",
    ".json": "json",
    ".md": "markdown",
    ".html": "html",
    ".css": "css",
    ".toml": "toml",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".sql": "sql",
    ".rs": "rust",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".go": "go",
    ".sh": "shell",
    ".ps1": "powershell",
}


def detect_language(relative: str) -> str:
    suffix = PurePosixPath(relative).suffix.casefold()
    return LANGUAGE_BY_SUFFIX.get(suffix, "other")


def classify_role(relative: str) -> str:
    path = PurePosixPath(relative)
    parts = {part.casefold() for part in path.parts}
    name = path.name.casefold()
    if "test" in parts or name.startswith("test_") or name.endswith("_test.py"):
        return "test"
    if name in {"readme.md", "changelog.md", "license", "license.md"}:
        return "documentation"
    if name in {
        "pyproject.toml",
        "package.json",
        "cargo.toml",
        "cmakelists.txt",
        "requirements.txt",
        "setup.cfg",
        "tsconfig.json",
        "runtime-defaults.json",
    }:
        return "configuration"
    if path.suffix.casefold() in {".md", ".rst", ".txt"} and "docs" in parts:
        return "documentation"
    return "source"
