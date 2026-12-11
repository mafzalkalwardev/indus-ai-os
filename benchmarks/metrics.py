"""Benchmark metric definitions and aggregation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class RunMetrics:
    model_id: str
    task_id: str
    category: str
    architecture: str  # dense_small | dense_large | moe
    startup_ms: float | None = None
    time_to_first_token_ms: float | None = None
    prompt_tokens_per_s: float | None = None
    generation_tokens_per_s: float | None = None
    ram_bytes: int | None = None
    vram_bytes: int | None = None
    peak_memory_bytes: int | None = None
    context_capacity: int | None = None
    task_completion_ms: float | None = None
    structured_output_accuracy: float | None = None
    tool_selection_accuracy: float | None = None
    coding_correctness: float | None = None
    reasoning_accuracy: float | None = None
    instruction_following: float | None = None
    multilingual_quality: float | None = None
    error_recovery: float | None = None
    task_success: bool | None = None
    score: float | None = None
    details: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def score_run(metrics: RunMetrics) -> float:
    """Combine available accuracy-like fields into a 0–1 score; None fields ignored."""
    fields = [
        metrics.structured_output_accuracy,
        metrics.tool_selection_accuracy,
        metrics.coding_correctness,
        metrics.reasoning_accuracy,
        metrics.instruction_following,
        metrics.multilingual_quality,
        metrics.error_recovery,
        1.0 if metrics.task_success else (0.0 if metrics.task_success is False else None),
    ]
    values = [value for value in fields if value is not None]
    if not values:
        return 0.0
    return sum(values) / len(values)


def aggregate_by_model(runs: list[RunMetrics]) -> dict[str, dict[str, float]]:
    grouped: dict[str, list[RunMetrics]] = {}
    for run in runs:
        grouped.setdefault(run.model_id, []).append(run)
    summary: dict[str, dict[str, float]] = {}
    for model_id, items in grouped.items():
        successes = [1.0 if item.task_success else 0.0 for item in items if item.task_success is not None]
        scores = [score_run(item) for item in items]
        ttft = [item.time_to_first_token_ms for item in items if item.time_to_first_token_ms is not None]
        gen = [item.generation_tokens_per_s for item in items if item.generation_tokens_per_s is not None]
        summary[model_id] = {
            "runs": float(len(items)),
            "mean_score": sum(scores) / len(scores) if scores else 0.0,
            "success_rate": sum(successes) / len(successes) if successes else 0.0,
            "mean_ttft_ms": sum(ttft) / len(ttft) if ttft else 0.0,
            "mean_generation_tps": sum(gen) / len(gen) if gen else 0.0,
        }
    return summary
