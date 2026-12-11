"""Self-contained deployment package verification (C017 scaffolding)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path


REQUIRED_ENTRIES = (
    "backend/indus/__init__.py",
    "branding/logo.svg",
    "docs/cursor/MISSION_LEDGER.json",
    "pyproject.toml",
)


@dataclass
class PackageManifest:
    root: str
    entries: dict[str, str]
    relocatable: bool = True
    offline: bool = True
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_package_manifest(root: Path, *, relative_paths: tuple[str, ...] = REQUIRED_ENTRIES) -> PackageManifest:
    root = Path(root)
    entries: dict[str, str] = {}
    notes: list[str] = []
    for rel in relative_paths:
        path = root / rel
        if not path.exists():
            notes.append(f"missing:{rel}")
            continue
        entries[rel.replace("\\", "/")] = _sha256(path)
    notes.append("Manifest verifies integrity only; does not authorize execution.")
    return PackageManifest(str(root.resolve()), entries, notes=notes)


def verify_package_manifest(root: Path, manifest: PackageManifest | dict) -> list[str]:
    root = Path(root)
    data = manifest.to_dict() if isinstance(manifest, PackageManifest) else manifest
    errors: list[str] = []
    for rel, expected in data.get("entries", {}).items():
        path = root / rel
        if not path.exists():
            errors.append(f"missing:{rel}")
            continue
        actual = _sha256(path)
        if actual != expected:
            errors.append(f"digest_mismatch:{rel}")
    return errors


def write_package_manifest(path: Path, manifest: PackageManifest) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest.to_dict(), indent=2) + "\n", encoding="utf-8")
