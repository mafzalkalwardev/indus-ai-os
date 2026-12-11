"""Feature flags for gradual Cursor↔Codex integration."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class FeatureFlags:
    gpu_advisory_api: bool = False
    recommend_api: bool = False
    autodev_api: bool = False
    mesh_api: bool = False
    startup_intel_on_launch: bool = False
    skill_registry_api: bool = False
    control_center_adapters: bool = False
    live_model_acceptance: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


DEFAULT_FLAGS = FeatureFlags()


def load_feature_flags(path: Path | None = None) -> FeatureFlags:
    if path is None or not path.exists():
        return DEFAULT_FLAGS
    data = json.loads(path.read_text(encoding="utf-8"))
    known = {field.name for field in FeatureFlags.__dataclass_fields__.values()}  # type: ignore[attr-defined]
    filtered = {key: value for key, value in data.items() if key in known}
    return FeatureFlags(**{**DEFAULT_FLAGS.to_dict(), **filtered})


def save_feature_flags(path: Path, flags: FeatureFlags) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(flags.to_dict(), indent=2) + "\n", encoding="utf-8")
