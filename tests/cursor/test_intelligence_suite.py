from pathlib import Path

from benchmarks.intelligence.suite import run_intelligence_suite


def test_c003_intelligence_suite(tmp_path: Path):
    report = run_intelligence_suite(Path.cwd(), work_dir=tmp_path / "intel")
    assert report["live_verified"] is False
    assert report["label"] == "synthetic-fixture"
    assert report["passed"] is True
    names = {item["name"] for item in report["results"]}
    required = {
        "knowledge_retrieval_accuracy",
        "experience_reuse",
        "skill_selection",
        "distributed_task_scheduling",
        "unauthorized_worker_rejection",
        "malicious_task_rejection",
        "worker_failure_recovery",
        "artifact_integrity",
        "startup_goal_recovery",
        "cross_project_isolation",
    }
    assert required <= names
