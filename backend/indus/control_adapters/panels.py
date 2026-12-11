"""Documented adapter payloads for a future unified control center."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from indus.integration.health import check_cursor_modules
from indus.integration.flags import FeatureFlags


@dataclass
class Panel:
    id: str
    title: str
    live: bool
    data: dict[str, Any]
    source: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ControlCenterSnapshot:
    branding: dict[str, str]
    panels: list[Panel]
    feature_flags: dict[str, bool]
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "branding": self.branding,
            "panels": [panel.to_dict() for panel in self.panels],
            "feature_flags": self.feature_flags,
            "notes": self.notes,
        }


def build_control_center_snapshot(
    *,
    flags: FeatureFlags | None = None,
    hardware: dict | None = None,
    mesh: dict | None = None,
    knowledge_manifest: dict | None = None,
    demo: bool = True,
) -> ControlCenterSnapshot:
    flags = flags or FeatureFlags()
    health = check_cursor_modules()
    panels = [
        Panel("hardware", "Hardware overview", live=not demo and hardware is not None, data=hardware or {"demo": True}, source="indus.hardware"),
        Panel("models", "Model management", False, {"routing": "indus.model_routing"}, "cursor-adapter"),
        Panel("goals", "Autonomous goals", False, {"note": "Codex goals API remains authoritative"}, "codex"),
        Panel("workforce", "Agent workforce", False, {"module": "indus.workforce"}, "cursor-adapter"),
        Panel("knowledge", "Knowledge library", live=knowledge_manifest is not None, data=knowledge_manifest or {}, source="indus.permanent_knowledge"),
        Panel("experience", "Experience history", False, {}, "indus.experience"),
        Panel("skills", "Skill registry", False, {}, "indus.skills"),
        Panel("mesh", "Compute Mesh", live=mesh is not None, data=mesh or {"demo": True}, source="indus.mesh"),
        Panel("workers", "Worker management", False, {}, "worker.indus_worker"),
        Panel("security", "Security approvals", False, {"note": "Codex owner/tool broker"}, "codex"),
        Panel("module_health", "Cursor module health", True, health.to_dict(), "indus.integration"),
    ]
    return ControlCenterSnapshot(
        branding={"name": "INDUS AI OS", "logo": "branding/logo.svg", "tagline": "Your Intelligence. Your Infrastructure."},
        panels=panels,
        feature_flags=flags.to_dict(),
        notes=[
            "Adapters only — do not edit Codex dashboard files without coordination.",
            "Distinguish live telemetry from demonstration data via Panel.live.",
        ],
    )
