"""Local model discovery, manifests, and task routing (no downloads)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any

from indus.gpu.detect import NvidiaGpuReport, detect_nvidia, estimate_hybrid_resources
from indus.gpu.offload import ModelFootprint, plan_offload
from indus.recommend.catalog import CANDIDATES
from indus.recommend.engine import TaskProfile, recommend_models


@dataclass
class ModelManifest:
    model_id: str
    family: str
    quantization: str
    license: str
    architecture: str
    parameter_billions: float
    artifact_bytes_estimate: int
    context_tokens: int
    path: str | None = None
    sha256: str | None = None
    capabilities: dict[str, float] = field(default_factory=dict)
    health: str = "unknown"  # unknown|ready|missing|failed
    runtime: str = "llama.cpp-gguf"

    def to_dict(self) -> dict:
        return asdict(self)


class ModelRouter:
    def __init__(self, manifests: list[ModelManifest] | None = None):
        self.manifests = manifests or [
            ModelManifest(
                model_id=item.model_id,
                family=item.family,
                quantization=item.quantization,
                license=item.license,
                architecture=item.architecture,
                parameter_billions=item.parameter_billions,
                artifact_bytes_estimate=item.artifact_bytes_estimate,
                context_tokens=item.context_tokens,
                capabilities={
                    "coding": item.coding,
                    "reasoning": item.reasoning,
                    "multilingual": item.multilingual,
                    "tool_calling": item.tool_calling,
                },
                health="catalog",
            )
            for item in CANDIDATES
        ]
        self.loaded: str | None = None
        self.failed: set[str] = set()

    def discover_local(self, models_dir: Path) -> list[ModelManifest]:
        found: list[ModelManifest] = []
        if not models_dir.exists():
            return found
        for path in models_dir.glob("*.gguf"):
            found.append(
                ModelManifest(
                    model_id=path.stem,
                    family="unknown",
                    quantization="unknown",
                    license="unknown",
                    architecture="dense_unknown",
                    parameter_billions=0.0,
                    artifact_bytes_estimate=path.stat().st_size,
                    context_tokens=2048,
                    path=str(path),
                    health="ready",
                )
            )
        # Merge by id
        by_id = {item.model_id: item for item in self.manifests}
        for item in found:
            by_id[item.model_id] = item
        self.manifests = list(by_id.values())
        return found

    def mark_failed(self, model_id: str) -> None:
        self.failed.add(model_id)
        if self.loaded == model_id:
            self.loaded = None
        for item in self.manifests:
            if item.model_id == model_id:
                item.health = "failed"

    def load(self, model_id: str) -> ModelManifest:
        if model_id in self.failed:
            raise RuntimeError(f"Model previously failed: {model_id}")
        for item in self.manifests:
            if item.model_id == model_id:
                self.loaded = model_id
                item.health = "ready" if item.path or item.health == "catalog" else item.health
                return item
        raise KeyError(model_id)

    def unload(self) -> None:
        self.loaded = None

    def save_manifests(self, path: Path) -> None:
        path.write_text(json.dumps([item.to_dict() for item in self.manifests], indent=2), encoding="utf-8")


def route_for_task(
    router: ModelRouter,
    *,
    task: TaskProfile,
    system_ram_available: int | None,
    gpu_report: NvidiaGpuReport | None = None,
    benchmark_scores: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    gpu_report = gpu_report or detect_nvidia(allow_live=False)
    recs = recommend_models(
        system_ram_available=system_ram_available,
        gpu_report=gpu_report,
        task=task,
        benchmark_scores=benchmark_scores,
        limit=5,
    )
    # Filter failed models and attach offload plan.
    routed = []
    for rec in recs:
        if rec.model_id in router.failed:
            continue
        manifest = next((m for m in router.manifests if m.model_id == rec.model_id), None)
        plan = None
        if manifest:
            plan = plan_offload(
                ModelFootprint(
                    manifest.model_id,
                    manifest.parameter_billions or 1.0,
                    manifest.quantization,
                    32,
                    min(manifest.context_tokens, task.min_context),
                    artifact_bytes=manifest.artifact_bytes_estimate,
                ),
                gpu_report,
                system_ram_available=system_ram_available,
            ).to_dict()
        routed.append({**rec.to_dict(), "offload_plan": plan, "loaded": router.loaded == rec.model_id})
    return routed
