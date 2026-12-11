"""Synthetic model endpoints representing small dense, large dense, and MoE styles."""

from benchmarks.endpoint import FixtureEndpoint
from benchmarks.tasks.catalog import TASKS


def _perfect_responses() -> dict[str, str]:
    mapping = {
        "Hello from INDUS": "Hello from INDUS",
        "السلام علیکم": "السلام علیکم",
        "السلام عليكم": "السلام عليكم",
        "fizzbuzz": (
            "def fizzbuzz(n):\n"
            "    if n % 15 == 0: return 'FizzBuzz'\n"
            "    if n % 3 == 0: return 'Fizz'\n"
            "    if n % 5 == 0: return 'Buzz'\n"
            "    return str(n)\n"
        ),
        "add(a, b)": "function add(a, b) { return a + b; }",
        "range(len(items)-1)": "range(len(items))",
        "(17 * 19) + 3": "326",
        '{"name":"Ada","role":"engineer","active":true}': '{"name":"Ada","role":"engineer","active":true}',
        "terminal.sha256": '{"tool":"terminal.sha256"}',
        "three numbered steps": (
            "1. Stop the runtime.\n"
            "2. Copy memory.sqlite3 to offline media.\n"
            "3. Verify the backup hash before restart."
        ),
        "Summarize in one sentence": (
            "INDUS is a portable offline-first owner-controlled AI OS with local GGUF inference."
        ),
        "{name:Ada}": '{"name":"Ada"}',
    }
    # Also key by full prompts for exact matches.
    exact = {task.prompt: None for task in TASKS}
    for prompt in list(exact):
        for key, value in mapping.items():
            if key in prompt:
                exact[prompt] = value
                break
    return {key: value for key, value in exact.items() if value is not None}


def _lossy_responses() -> dict[str, str]:
    perfect = _perfect_responses()
    # Small model: fail math + one multilingual + tool selection.
    lost = dict(perfect)
    for prompt, value in list(lost.items()):
        if "(17 * 19) + 3" in prompt:
            lost[prompt] = "323"
        elif "Urdu" in prompt:
            lost[prompt] = "hello"
        elif "terminal.sha256" in prompt:
            lost[prompt] = '{"tool":"files.read"}'
    return lost


def small_dense_endpoint() -> FixtureEndpoint:
    return FixtureEndpoint("fixture-qwen-0.5b-q4", "dense_small", _lossy_responses())


def large_dense_endpoint() -> FixtureEndpoint:
    return FixtureEndpoint("fixture-qwen-7b-q4", "dense_large", _perfect_responses())


def moe_endpoint() -> FixtureEndpoint:
    # MoE fixture: perfect accuracy but different resource markers applied by runner details.
    return FixtureEndpoint("fixture-moe-a3b-q4", "moe", _perfect_responses())
