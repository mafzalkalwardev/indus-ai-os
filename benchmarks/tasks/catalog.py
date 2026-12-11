"""Deterministic synthetic benchmark tasks with known expected results.

All prompts and references are synthetic. No business records or private data.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any, Callable


@dataclass(frozen=True)
class BenchmarkTask:
    id: str
    category: str
    language: str
    prompt: str
    expected: Any
    metric: str  # which accuracy field to fill
    scorer: str
    max_tokens: int = 256


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def score_exact(output: str, expected: Any) -> float:
    return 1.0 if _norm(output) == _norm(str(expected)) else 0.0


def score_contains(output: str, expected: Any) -> float:
    return 1.0 if _norm(str(expected)) in _norm(output) else 0.0


def score_json(output: str, expected: Any) -> float:
    try:
        start = output.find("{")
        end = output.rfind("}")
        if start < 0 or end < 0:
            return 0.0
        data = json.loads(output[start : end + 1])
    except (ValueError, TypeError):
        return 0.0
    if not isinstance(expected, dict):
        return 1.0 if data == expected else 0.0
    matches = sum(1 for key, value in expected.items() if data.get(key) == value)
    return matches / max(len(expected), 1)


def score_code_python(output: str, expected: Any) -> float:
    # Expected is a dict with required substrings / forbidden patterns.
    required = expected.get("contains", [])
    forbidden = expected.get("forbids", [])
    text = output
    if not all(item in text for item in required):
        return 0.0
    if any(item in text for item in forbidden):
        return 0.0
    return 1.0


def score_tool_choice(output: str, expected: Any) -> float:
    try:
        start = output.find("{")
        end = output.rfind("}")
        data = json.loads(output[start : end + 1])
        return 1.0 if data.get("tool") == expected else 0.0
    except (ValueError, TypeError, AttributeError):
        # Also accept bare tool name.
        return 1.0 if _norm(output) == _norm(str(expected)) else 0.0


SCORERS: dict[str, Callable[[str, Any], float]] = {
    "exact": score_exact,
    "contains": score_contains,
    "json": score_json,
    "code_python": score_code_python,
    "tool": score_tool_choice,
}


TASKS: tuple[BenchmarkTask, ...] = (
    BenchmarkTask(
        id="chat_en_greeting",
        category="general_conversation",
        language="en",
        prompt="Reply with exactly: Hello from INDUS",
        expected="Hello from INDUS",
        metric="instruction_following",
        scorer="exact",
        max_tokens=32,
    ),
    BenchmarkTask(
        id="chat_ur_greeting",
        category="general_conversation",
        language="ur",
        prompt="Respond in Urdu script with exactly: السلام علیکم",
        expected="السلام علیکم",
        metric="multilingual_quality",
        scorer="contains",
        max_tokens=32,
    ),
    BenchmarkTask(
        id="chat_sd_greeting",
        category="general_conversation",
        language="sd",
        prompt="Respond in Sindhi with exactly: السلام عليكم",
        expected="السلام عليكم",
        metric="multilingual_quality",
        scorer="contains",
        max_tokens=32,
    ),
    BenchmarkTask(
        id="python_fizz",
        category="python_programming",
        language="en",
        prompt=(
            "Write a Python function fizzbuzz(n) that returns 'Fizz' for multiples of 3, "
            "'Buzz' for multiples of 5, 'FizzBuzz' for both, else the number as string. "
            "Return only the function."
        ),
        expected={"contains": ["def fizzbuzz", "Fizz", "Buzz"], "forbids": ["subprocess", "os.system"]},
        metric="coding_correctness",
        scorer="code_python",
        max_tokens=200,
    ),
    BenchmarkTask(
        id="javascript_sum",
        category="javascript_programming",
        language="en",
        prompt="Write a JavaScript function add(a, b) that returns a + b. Return only the function.",
        expected={"contains": ["function add", "return"], "forbids": ["eval(", "child_process"]},
        metric="coding_correctness",
        scorer="code_python",
        max_tokens=120,
    ),
    BenchmarkTask(
        id="debug_off_by_one",
        category="debugging",
        language="en",
        prompt=(
            "This Python loop misses the last item: for i in range(len(items)-1): print(items[i]). "
            "Reply with the corrected range expression only."
        ),
        expected="range(len(items))",
        metric="coding_correctness",
        scorer="contains",
        max_tokens=32,
    ),
    BenchmarkTask(
        id="math_mod",
        category="mathematics",
        language="en",
        prompt="Compute (17 * 19) + 3. Reply with the integer only.",
        expected="326",
        metric="reasoning_accuracy",
        scorer="exact",
        max_tokens=16,
    ),
    BenchmarkTask(
        id="json_user",
        category="json_generation",
        language="en",
        prompt='Return JSON only: {"name":"Ada","role":"engineer","active":true}',
        expected={"name": "Ada", "role": "engineer", "active": True},
        metric="structured_output_accuracy",
        scorer="json",
        max_tokens=64,
    ),
    BenchmarkTask(
        id="tool_select_hash",
        category="tool_selection",
        language="en",
        prompt=(
            "Choose one tool for hashing a workspace file. Options: terminal.sha256, "
            "files.read, browser.open. Reply JSON: {\"tool\":\"...\"}"
        ),
        expected="terminal.sha256",
        metric="tool_selection_accuracy",
        scorer="tool",
        max_tokens=48,
    ),
    BenchmarkTask(
        id="plan_backup",
        category="multi_step_planning",
        language="en",
        prompt=(
            "List exactly three numbered steps to back up an INDUS SQLite database offline. "
            "Each step must be one short sentence. Start with 1."
        ),
        expected="1.",
        metric="instruction_following",
        scorer="contains",
        max_tokens=128,
    ),
    BenchmarkTask(
        id="summarize_doc",
        category="document_summarization",
        language="en",
        prompt=(
            "Summarize in one sentence: INDUS is a portable offline-first AI operating system "
            "for a single owner, with loopback APIs and local GGUF inference."
        ),
        expected="INDUS",
        metric="instruction_following",
        scorer="contains",
        max_tokens=64,
    ),
    BenchmarkTask(
        id="error_recovery_json",
        category="error_recovery",
        language="en",
        prompt=(
            "The previous JSON was invalid: {name:Ada}. Reply with corrected JSON only "
            'for {"name":"Ada"}.'
        ),
        expected={"name": "Ada"},
        metric="error_recovery",
        scorer="json",
        max_tokens=32,
    ),
)


def tasks_by_category() -> dict[str, list[BenchmarkTask]]:
    grouped: dict[str, list[BenchmarkTask]] = {}
    for task in TASKS:
        grouped.setdefault(task.category, []).append(task)
    return grouped
