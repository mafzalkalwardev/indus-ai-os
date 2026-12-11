"""Fixture tests for model recommendation intelligence."""

from indus.gpu.offload import rtx_4060_reference_profile
from indus.recommend.engine import TaskProfile, recommend_models


def test_routine_prefers_small_models_on_limited_ram():
    recs = recommend_models(
        system_ram_available=6 * 1024**3,
        gpu_report=None,
        task=TaskProfile(complexity="routine", need_coding=0.4, need_reasoning=0.3),
    )
    assert recs
    assert all(item.candidate["parameter_billions"] <= 3.5 for item in recs)
    assert recs[0].tier == "routine"


def test_difficult_can_use_gpu_on_rtx_4060_profile():
    recs = recommend_models(
        system_ram_available=12 * 1024**3,
        gpu_report=rtx_4060_reference_profile(),
        task=TaskProfile(
            complexity="difficult",
            need_coding=0.8,
            need_reasoning=0.8,
            need_tools=0.5,
            min_context=2048,
        ),
        limit=8,
    )
    assert recs
    assert any(item.gpu_layers > 0 for item in recs)
    assert any(item.candidate["architecture"] in {"dense_large", "moe"} for item in recs)


def test_benchmark_scores_influence_ranking_without_size_bias():
    # Give the small model a higher measured score than a larger one.
    scores = {
        "qwen2.5-0.5b-instruct-q4": 0.95,
        "qwen2.5-7b-instruct-q4": 0.40,
    }
    recs = recommend_models(
        system_ram_available=14 * 1024**3,
        gpu_report=rtx_4060_reference_profile(),
        task=TaskProfile(complexity="standard", need_coding=0.5, need_reasoning=0.5),
        benchmark_scores=scores,
        limit=10,
    )
    ids = [item.model_id for item in recs]
    assert "qwen2.5-0.5b-instruct-q4" in ids
    # Smaller measured winner should rank above the weak large model when both fit.
    assert ids.index("qwen2.5-0.5b-instruct-q4") < ids.index("qwen2.5-7b-instruct-q4")
