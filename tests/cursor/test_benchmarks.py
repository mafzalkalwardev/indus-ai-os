"""Fixture verification of the independent benchmark framework."""

from pathlib import Path

from benchmarks.fixtures import large_dense_endpoint, moe_endpoint, small_dense_endpoint
from benchmarks.report import write_reports
from benchmarks.runner import BenchmarkRunner
from benchmarks.tasks.catalog import TASKS, tasks_by_category


def test_task_catalog_covers_required_categories():
    categories = set(tasks_by_category())
    required = {
        "general_conversation",
        "python_programming",
        "javascript_programming",
        "debugging",
        "mathematics",
        "json_generation",
        "tool_selection",
        "multi_step_planning",
        "document_summarization",
        "error_recovery",
    }
    assert required <= categories
    languages = {task.language for task in TASKS}
    assert {"en", "ur", "sd"} <= languages


def test_fixture_suite_compares_architectures(tmp_path: Path):
    runner = BenchmarkRunner()
    result = runner.run_suite(
        [small_dense_endpoint(), large_dense_endpoint(), moe_endpoint()],
        live_verified=False,
        notes=["Synthetic fixtures only."],
    )
    assert result.live_verified is False
    assert len(result.runs) == len(TASKS) * 3
    assert result.summary["fixture-qwen-7b-q4"]["success_rate"] == 1.0
    assert result.summary["fixture-moe-a3b-q4"]["success_rate"] == 1.0
    assert result.summary["fixture-qwen-0.5b-q4"]["success_rate"] < 1.0
    # Larger fixture scores higher here, but recommendation layer must not assume that globally.
    assert result.summary["fixture-qwen-7b-q4"]["mean_score"] > result.summary["fixture-qwen-0.5b-q4"]["mean_score"]
    json_path, md_path = write_reports(result, tmp_path / "out")
    assert json_path.is_file() and md_path.is_file()
    text = md_path.read_text(encoding="utf-8")
    assert "Live verified: **False**" in text
    assert "fixture-qwen-7b-q4" in text
