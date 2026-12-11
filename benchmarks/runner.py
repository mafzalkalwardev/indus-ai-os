"""Run deterministic benchmark suites against inference endpoints."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import time
from typing import Iterable

from benchmarks.endpoint import InferenceEndpoint
from benchmarks.metrics import RunMetrics, aggregate_by_model, score_run
from benchmarks.tasks.catalog import SCORERS, TASKS, BenchmarkTask


@dataclass
class BenchmarkSuiteResult:
    started_at: str
    finished_at: str
    live_verified: bool
    runs: list[RunMetrics] = field(default_factory=list)
    summary: dict[str, dict[str, float]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "live_verified": self.live_verified,
            "runs": [run.to_dict() for run in self.runs],
            "summary": self.summary,
            "notes": self.notes,
        }


class BenchmarkRunner:
    def __init__(self, tasks: Iterable[BenchmarkTask] | None = None):
        self.tasks = tuple(tasks) if tasks is not None else TASKS

    def run_endpoint(
        self,
        endpoint: InferenceEndpoint,
        *,
        live_verified: bool = False,
        context_capacity: int | None = 2048,
    ) -> list[RunMetrics]:
        results: list[RunMetrics] = []
        for task in self.tasks:
            metrics = RunMetrics(
                model_id=endpoint.model_id,
                task_id=task.id,
                category=task.category,
                architecture=endpoint.architecture,
                context_capacity=context_capacity,
            )
            t0 = time.perf_counter()
            try:
                completion = endpoint.complete(task.prompt, task.max_tokens)
            except Exception as error:  # noqa: BLE001 — record and continue suite
                metrics.errors.append(str(error))
                metrics.task_success = False
                metrics.score = 0.0
                results.append(metrics)
                continue
            elapsed = (time.perf_counter() - t0) * 1000.0
            metrics.startup_ms = completion.startup_ms
            metrics.time_to_first_token_ms = completion.time_to_first_token_ms
            metrics.task_completion_ms = completion.elapsed_ms or elapsed
            metrics.ram_bytes = completion.ram_bytes
            metrics.vram_bytes = completion.vram_bytes
            metrics.peak_memory_bytes = completion.peak_memory_bytes
            if completion.prompt_tokens and completion.elapsed_ms:
                # Approximate prompt processing from total elapsed when streaming unavailable.
                metrics.prompt_tokens_per_s = completion.prompt_tokens / max(completion.elapsed_ms / 1000.0, 0.001)
            if completion.completion_tokens and completion.elapsed_ms:
                metrics.generation_tokens_per_s = (
                    completion.completion_tokens / max(completion.elapsed_ms / 1000.0, 0.001)
                )
            scorer = SCORERS[task.scorer]
            accuracy = scorer(completion.text, task.expected)
            setattr(metrics, task.metric, accuracy)
            metrics.task_success = accuracy >= 1.0
            metrics.details = {"output_preview": completion.text[:240]}
            metrics.score = score_run(metrics)
            results.append(metrics)
        return results

    def run_suite(
        self,
        endpoints: list[InferenceEndpoint],
        *,
        live_verified: bool = False,
        notes: list[str] | None = None,
    ) -> BenchmarkSuiteResult:
        started = datetime.now(UTC).isoformat()
        runs: list[RunMetrics] = []
        for endpoint in endpoints:
            runs.extend(self.run_endpoint(endpoint, live_verified=live_verified))
        finished = datetime.now(UTC).isoformat()
        return BenchmarkSuiteResult(
            started_at=started,
            finished_at=finished,
            live_verified=live_verified,
            runs=runs,
            summary=aggregate_by_model(runs),
            notes=list(notes or [])
            + ([] if live_verified else ["Fixture/synthetic endpoint results only; not live GPU/model verification."]),
        )
