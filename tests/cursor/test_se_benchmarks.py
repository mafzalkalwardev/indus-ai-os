"""Software-engineering benchmark suite fixtures."""

from pathlib import Path

from benchmarks.se.catalog import SE_TASKS
from benchmarks.se.projects_builder import build_all
from benchmarks.se.runner import run_se_suite


def test_catalog_has_at_least_20_tasks():
    assert len(SE_TASKS) >= 20
    categories = {task.category for task in SE_TASKS}
    required = {
        "python_function",
        "python_bugfix",
        "javascript_function",
        "api_endpoint",
        "json_validation",
        "sqlite",
        "html_css",
        "react_component",
        "unit_test_creation",
        "dependency_error",
        "multi_file",
        "config_repair",
        "documentation",
        "repository_navigation",
        "structured_planning",
        "tool_selection",
        "error_recovery",
        "context_retrieval",
        "permission_enforcement",
        "interrupted_recovery",
    }
    assert required <= categories


def test_se_suite_fixture_run(tmp_path: Path):
    build_all()
    # Run a representative subset for CI speed; full suite via scripts if needed.
    subset = tuple(task for task in SE_TASKS if task.id in {
        "se01_python_function",
        "se02_python_bugfix",
        "se17_error_recovery",
        "se19_permission",
        "se18_context_retrieval",
    })
    result = run_se_suite(tmp_path / "se", subset)
    assert result.live_verified is False
    assert result.success_rate == 1.0
    assert all("SYNTHETIC_FIXTURE_RESULT" in item.notes for item in result.results)
