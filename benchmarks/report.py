"""Write machine-readable JSON and readable Markdown benchmark reports."""

from __future__ import annotations

import json
from pathlib import Path

from benchmarks.runner import BenchmarkSuiteResult


def render_markdown(result: BenchmarkSuiteResult) -> str:
    lines = [
        "# INDUS Model Benchmark Report",
        "",
        f"- Started: `{result.started_at}`",
        f"- Finished: `{result.finished_at}`",
        f"- Live verified: **{result.live_verified}**",
        "",
        "## Summary by model",
        "",
        "| Model | Runs | Mean score | Success rate | Mean TTFT (ms) | Mean gen tok/s |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for model_id, stats in sorted(result.summary.items()):
        lines.append(
            f"| {model_id} | {int(stats['runs'])} | {stats['mean_score']:.3f} | "
            f"{stats['success_rate']:.3f} | {stats['mean_ttft_ms']:.1f} | {stats['mean_generation_tps']:.1f} |"
        )
    lines.extend(["", "## Per-task results", ""])
    for run in result.runs:
        status = "PASS" if run.task_success else "FAIL"
        lines.append(
            f"- `{run.model_id}` / `{run.task_id}` ({run.category}, {run.architecture}): "
            f"**{status}** score={run.score:.3f}"
        )
        if run.errors:
            lines.append(f"  - errors: {'; '.join(run.errors)}")
    if result.notes:
        lines.extend(["", "## Notes", ""])
        for note in result.notes:
            lines.append(f"- {note}")
    lines.append("")
    return "\n".join(lines)


def write_reports(result: BenchmarkSuiteResult, directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / "benchmark-results.json"
    md_path = directory / "benchmark-results.md"
    json_path.write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(result), encoding="utf-8")
    return json_path, md_path
