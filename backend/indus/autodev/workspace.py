"""Isolated disposable filesystem workspaces for autonomous development."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import time


class IsolatedWorkspace:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.meta = self.root / ".indus-autodev.json"

    @classmethod
    def create_from_template(cls, destination: Path, template: Path) -> "IsolatedWorkspace":
        if destination.exists():
            raise FileExistsError(destination)
        shutil.copytree(template, destination, ignore=shutil.ignore_patterns(
            ".git", ".venv", "node_modules", "__pycache__", "runtime-data", "*.gguf",
        ))
        workspace = cls(destination)
        workspace.write_meta({"created": time.time(), "template": str(template.resolve())})
        return workspace

    def write_meta(self, data: dict) -> None:
        self.meta.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def read_meta(self) -> dict:
        if not self.meta.exists():
            return {}
        return json.loads(self.meta.read_text(encoding="utf-8"))

    def write_text(self, relative: str, content: str) -> Path:
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Path escapes workspace")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def read_text(self, relative: str) -> str:
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Path escapes workspace")
        return path.read_text(encoding="utf-8")
