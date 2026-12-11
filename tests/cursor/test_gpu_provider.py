"""Fixture tests for isolated NVIDIA GPU provider (no live CUDA required)."""

from pathlib import Path

from indus.gpu.detect import (
    detect_nvidia,
    estimate_hybrid_resources,
    parse_cuda_version,
    parse_nvidia_smi_csv,
)
from indus.gpu.offload import (
    ModelFootprint,
    budget_context_tokens,
    plan_offload,
    report_compatibility,
    rtx_4060_reference_profile,
)
from indus.gpu.runtime import discover_cuda_llama


SMI_CSV = """\
0, NVIDIA GeForce RTX 4060, GPU-FIXTURE, 8188, 300, 7888, 560.94
1, NVIDIA GeForce RTX 3060, GPU-FIXTURE-2, 12288, 100, 12188, 560.94
"""


def test_parse_cuda_and_multi_gpu_csv():
    assert parse_cuda_version("CUDA Version: 12.6") == "12.6"
    devices = parse_nvidia_smi_csv(SMI_CSV, cuda_version="12.6")
    assert len(devices) == 2
    assert devices[0].name.startswith("NVIDIA GeForce RTX 4060")
    assert devices[0].dedicated_vram_free_mib == 7888
    assert devices[1].dedicated_vram_total_mib == 12288


def test_detect_nvidia_with_injected_runner():
    def runner(command, timeout):
        if len(command) == 1:
            return 0, "NVIDIA-SMI 560.94       Driver Version: 560.94       CUDA Version: 12.6\n", ""
        return 0, "0, NVIDIA GeForce RTX 4060, GPU-X, 8188, 200, 7988, 560.94\n", ""

    report = detect_nvidia(runner=runner, smi_path=Path("fixture-nvidia-smi"), allow_live=False)
    assert report.available
    assert report.cuda_version == "12.6"
    assert report.live_verified is False
    assert report.devices[0].dedicated_vram_free_mib == 7988


def test_detect_absent_without_live():
    report = detect_nvidia(allow_live=False)
    assert report.available is False
    assert report.live_verified is False


def test_hybrid_estimate_keeps_ram_and_vram_separate():
    report = rtx_4060_reference_profile()
    estimate = estimate_hybrid_resources(
        report,
        system_total=16 * 1024**3,
        system_available=12 * 1024**3,
    )
    assert estimate.vram_total_bytes == 8188 * 1024**2
    assert estimate.system_ram_budget_bytes == 12 * 1024**3 - 2 * 1024**3
    assert "separate pools" in " ".join(estimate.notes).lower()


def test_offload_plan_cpu_fallback_and_hybrid():
    tiny = ModelFootprint("tiny", 0.5, "Q4_K_M", 24, 2048, artifact_bytes=400_000_000)
    huge = ModelFootprint("huge", 70.0, "Q4_K_M", 80, 4096, artifact_bytes=40_000_000_000)
    report = rtx_4060_reference_profile()
    hybrid = plan_offload(tiny, report, system_ram_available=12 * 1024**3)
    assert hybrid.recommended_gpu_layers > 0
    assert hybrid.cpu_fallback is False
    cpu = plan_offload(huge, report, system_ram_available=8 * 1024**3)
    # May offload some layers or fall back; exhaustion strategy must be set.
    assert cpu.exhaustion_strategy
    none = plan_offload(tiny, detect_nvidia(allow_live=False), system_ram_available=8 * 1024**3)
    assert none.recommended_gpu_layers == 0
    assert none.cpu_fallback is True


def test_context_budget_and_compatibility():
    tokens = budget_context_tokens(
        layer_count=32,
        gpu_layers=16,
        vram_free_bytes=6 * 1024**3,
        ram_budget_bytes=4 * 1024**3,
        weight_bytes_on_gpu=2 * 1024**3,
        weight_bytes_on_cpu=1 * 1024**3,
    )
    assert 256 <= tokens <= 8192
    model = ModelFootprint("qwen-0.5b", 0.5, "Q4_K_M", 24, 2048, artifact_bytes=400_000_000)
    compat = report_compatibility(model, rtx_4060_reference_profile(), system_ram_available=12 * 1024**3)
    assert compat.compatible
    assert compat.plan is not None


def test_cuda_llama_discovery_fixture_help():
    help_text = "usage: llama-server --n-gpu-layers N\nEnable ggml-cuda offload\n"
    result = discover_cuda_llama(
        allow_live=False,
        extra_paths=(Path("C:/fixture/llama-server.exe"),),
        fixture_help={"C:/fixture/llama-server.exe": help_text},
    )
    assert result.cuda_build is True
    assert result.live_verified is False
