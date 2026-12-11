"""Recommend models from hardware, task needs, and optional benchmark scores."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from indus.gpu.detect import HOST_RESERVE_GIB, GiB, NvidiaGpuReport
from indus.gpu.offload import ModelFootprint, plan_offload
from indus.recommend.catalog import CANDIDATES, ModelCandidate


@dataclass(frozen=True)
class TaskProfile:
    complexity: str  # routine | standard | difficult
    need_coding: float = 0.0
    need_reasoning: float = 0.0
    need_multilingual: float = 0.0
    need_tools: float = 0.0
    min_context: int = 2048


@dataclass(frozen=True)
class Recommendation:
    model_id: str
    score: float
    tier: str
    reasons: tuple[str, ...]
    gpu_layers: int
    fits: bool
    candidate: dict

    def to_dict(self) -> dict:
        return asdict(self)


def _capability_score(candidate: ModelCandidate, task: TaskProfile) -> float:
    return (
        candidate.coding * task.need_coding
        + candidate.reasoning * task.need_reasoning
        + candidate.multilingual * task.need_multilingual
        + candidate.tool_calling * task.need_tools
    ) / max(
        task.need_coding + task.need_reasoning + task.need_multilingual + task.need_tools,
        0.01,
    )


def _complexity_gate(candidate: ModelCandidate, task: TaskProfile) -> bool:
    if task.complexity == "routine":
        return candidate.architecture in {"dense_small", "moe"} and candidate.parameter_billions <= 3.5
    if task.complexity == "standard":
        return candidate.parameter_billions <= 8.0
    return True  # difficult: allow larger when resources permit


def recommend_models(
    *,
    system_ram_available: int | None,
    gpu_report: NvidiaGpuReport | None = None,
    task: TaskProfile | None = None,
    benchmark_scores: dict[str, float] | None = None,
    candidates: tuple[ModelCandidate, ...] | None = None,
    host_reserve_gib: int = HOST_RESERVE_GIB,
    limit: int = 5,
) -> list[Recommendation]:
    """Return ranked recommendations. Larger is not assumed better."""
    task = task or TaskProfile(complexity="routine", need_coding=0.3, need_reasoning=0.3)
    gpu_report = gpu_report or NvidiaGpuReport(False, None, None, None)
    pool = candidates or CANDIDATES
    ranked: list[Recommendation] = []

    for candidate in pool:
        if candidate.context_tokens < task.min_context:
            continue
        if not _complexity_gate(candidate, task):
            continue
        footprint = ModelFootprint(
            model_id=candidate.model_id,
            parameter_billions=candidate.parameter_billions,
            quantization=candidate.quantization,
            layer_count=candidate.layer_count,
            context_tokens=min(candidate.context_tokens, max(task.min_context, 2048)),
            artifact_bytes=candidate.artifact_bytes_estimate,
            dense=candidate.architecture != "moe",
            moe_active_param_billions=candidate.parameter_billions if candidate.architecture == "moe" else None,
        )
        plan = plan_offload(
            footprint,
            gpu_report,
            system_ram_available=system_ram_available,
            host_reserve_gib=host_reserve_gib,
        )
        fits = plan.fits_ram and (plan.recommended_gpu_layers > 0 or plan.fits_vram)
        if system_ram_available is not None and not plan.fits_ram and plan.recommended_gpu_layers == 0:
            # Cannot run at all.
            continue
        if system_ram_available is not None:
            # Extra hard gate: artifact alone must leave host reserve.
            budget = max(0, system_ram_available - host_reserve_gib * GiB)
            if plan.recommended_gpu_layers == 0 and candidate.artifact_bytes_estimate > budget:
                continue

        capability = _capability_score(candidate, task)
        bench = (benchmark_scores or {}).get(candidate.model_id)
        # Prefer measured benchmarks when present; never assume larger=better.
        size_penalty = min(candidate.parameter_billions / 30.0, 0.35)
        score = capability * 0.55 + (bench if bench is not None else capability) * 0.35 - size_penalty * 0.25
        if task.complexity == "routine" and candidate.architecture == "dense_small":
            score += 0.08
        if task.complexity == "difficult" and candidate.architecture in {"dense_large", "moe"} and fits:
            score += 0.05
        if not fits:
            score -= 0.2

        reasons = [
            f"family={candidate.family}",
            f"quant={candidate.quantization}",
            f"license={candidate.license}",
            f"gpu_layers={plan.recommended_gpu_layers}/{plan.total_layers}",
            plan.exhaustion_strategy,
        ]
        if bench is not None:
            reasons.append(f"benchmark_score={bench:.3f}")
        if candidate.notes:
            reasons.append(candidate.notes)
        tier = "routine" if candidate.parameter_billions <= 3.5 else (
            "standard" if candidate.parameter_billions <= 8 else "difficult"
        )
        ranked.append(
            Recommendation(
                model_id=candidate.model_id,
                score=round(score, 4),
                tier=tier,
                reasons=tuple(reasons),
                gpu_layers=plan.recommended_gpu_layers,
                fits=fits or plan.fits_ram,
                candidate=candidate.to_dict(),
            )
        )

    ranked.sort(key=lambda item: (item.fits, item.score), reverse=True)
    return ranked[:limit]
