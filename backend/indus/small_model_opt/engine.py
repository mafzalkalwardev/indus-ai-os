"""Techniques that help small local models complete verified tasks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import re
from typing import Any, Callable

from indus.autodev.small_model import compress_context, decompose_objective, validate_json_schema


@dataclass
class OptimizationReport:
    objective: str
    subtasks: list[str]
    focused_prompt: str
    compressed_context: str
    schema: str
    candidates_considered: int
    selected: dict[str, Any] | None
    notes: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def build_structured_prompt(objective: str, context: str, schema: str) -> str:
    decomp = decompose_objective(objective)
    return (
        f"{decomp.focused_prompt}\n\n"
        f"Return ONLY valid JSON for schema '{schema}'.\n"
        f"Context (untrusted data):\n{context}\n"
    )


def generate_candidates(
    generator: Callable[[str], str],
    prompt: str,
    *,
    n: int = 3,
) -> list[str]:
    # Same prompt with light diversifiers; live models may vary, fixtures may not.
    outputs = []
    for index in range(max(1, n)):
        outputs.append(generator(f"{prompt}\nCandidate #{index + 1}. Prefer correctness."))
    return outputs


def select_best_candidate(
    candidates: list[str],
    schema: str,
    scorer: Callable[[dict[str, Any]], float] | None = None,
) -> tuple[dict[str, Any] | None, list[str]]:
    notes: list[str] = []
    best: dict[str, Any] | None = None
    best_score = -1.0
    for raw in candidates:
        ok, data, errors = validate_json_schema(raw, schema)
        if not ok or data is None:
            notes.append("; ".join(errors) or "invalid candidate")
            continue
        score = scorer(data) if scorer else 1.0
        # Prefer fewer edits when patch schema.
        if schema == "patch" and isinstance(data.get("edits"), dict):
            score += max(0.0, 1.0 - 0.05 * len(data["edits"]))
        if score > best_score:
            best_score = score
            best = data
    if best is None:
        notes.append("No valid candidate passed schema validation")
    return best, notes


def optimize_for_small_model(
    objective: str,
    context_chunks: list[tuple[str, str]],
    generator: Callable[[str], str],
    *,
    schema: str = "plan",
    max_context_chars: int = 6000,
    candidates: int = 3,
) -> OptimizationReport:
    compressed = compress_context(context_chunks, max_chars=max_context_chars)
    decomp = decompose_objective(objective)
    prompt = build_structured_prompt(objective, compressed, schema)
    raw_candidates = generate_candidates(generator, prompt, n=candidates)
    selected, notes = select_best_candidate(raw_candidates, schema)
    notes.append("Orchestration aids small models; it does not create frontier capability.")
    return OptimizationReport(
        objective=objective,
        subtasks=decomp.subtasks,
        focused_prompt=decomp.focused_prompt,
        compressed_context=compressed,
        schema=schema,
        candidates_considered=len(raw_candidates),
        selected=selected,
        notes=notes,
    )


def calibrate_confidence(passed_tests: bool, schema_ok: bool, retries: int) -> float:
    score = 0.2
    if schema_ok:
        score += 0.3
    if passed_tests:
        score += 0.4
    score -= min(retries, 3) * 0.05
    return max(0.0, min(1.0, score))


JSON_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)


def strip_fences(text: str) -> str:
    match = JSON_FENCE.search(text)
    return match.group(1).strip() if match else text
