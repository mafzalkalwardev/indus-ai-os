"""Secure artifact distribution manifests for enrolled workers."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
from pathlib import Path
import shutil


@dataclass
class ArtifactManifest:
    name: str
    version: str
    sha256: str
    size_bytes: int
    relative_path: str
    compatible_runtimes: list[str]
    license: str

    def to_dict(self) -> dict:
        return asdict(self)


class ArtifactDistributor:
    def __init__(self, cache_root: Path, *, quota_bytes: int = 2 * 1024**3):
        self.cache_root = Path(cache_root)
        self.cache_root.mkdir(parents=True, exist_ok=True)
        self.quota_bytes = quota_bytes
        self.cancelled: set[str] = set()

    def build_manifest(self, source: Path, *, name: str, version: str, license: str = "unknown",
                       runtimes: list[str] | None = None) -> ArtifactManifest:
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        return ArtifactManifest(
            name=name,
            version=version,
            sha256=digest,
            size_bytes=len(data),
            relative_path=source.name,
            compatible_runtimes=runtimes or ["llama.cpp"],
            license=license,
        )

    def usage_bytes(self) -> int:
        total = 0
        for path in self.cache_root.rglob("*"):
            if path.is_file():
                total += path.stat().st_size
        return total

    def transfer(self, source: Path, manifest: ArtifactManifest, worker_cache_name: str) -> Path:
        if manifest.name in self.cancelled:
            raise RuntimeError("Transfer cancelled")
        # Never distribute knowledge DB / vault / owner auth.
        banned = {"owner-auth.json", "credential-vault.json", "knowledge.sqlite3", "memory.sqlite3"}
        if source.name in banned or "vault" in source.name.casefold():
            raise PermissionError("Private owner artifacts cannot be distributed to workers")
        if self.usage_bytes() + manifest.size_bytes > self.quota_bytes:
            raise OSError("Worker cache quota exceeded")
        destination = self.cache_root / worker_cache_name / manifest.relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            existing = hashlib.sha256(destination.read_bytes()).hexdigest()
            if existing == manifest.sha256:
                return destination  # duplicate detection
        # Resumable-ish: write temp then replace.
        temp = destination.with_suffix(destination.suffix + ".partial")
        shutil.copyfile(source, temp)
        digest = hashlib.sha256(temp.read_bytes()).hexdigest()
        if digest != manifest.sha256:
            temp.unlink(missing_ok=True)
            raise ValueError("SHA-256 mismatch after transfer")
        temp.replace(destination)
        return destination

    def cancel(self, name: str) -> None:
        self.cancelled.add(name)

    def cleanup(self, worker_cache_name: str) -> None:
        target = self.cache_root / worker_cache_name
        if target.exists():
            shutil.rmtree(target)
