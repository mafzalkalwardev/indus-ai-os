"""GPU layer offload recommendations and context-window budgeting.

Estimates are conservative heuristics for planning only. They do not launch
models and must not be treated as live VRAM measurements.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from indus.gpu.detect import HOST_RESERVE_GIB, GiB, MiB, NvidiaGpuReport



# Rough Q4_K bytes-per-parameter and KV overhead factors used only for planning.
Q4_BYTES_PER_PARAM = 0.55
KV_BYTES_PER_TOKEN_PER_LAYER = 16  # very rough GQA-agnostic stand-in
RUNTIME_OVERHEAD_MIB = 256
VRAM_SAFETY_MIB = 512


@dataclass(frozen=True)
class ModelFootprint:
    model_id: str
    parameter_billions: float
    quantization: str
    layer_count: int
    context_tokens: int
    artifact_bytes: int | None = None
    dense: bool = True
    moe_active_param_billions: float | None = None


@dataclass(frozen=True)
class OffloadPlan:
    model_id: str
    recommended_gpu_layers: int
    total_layers: int
    estimated_vram_bytes: int
    estimated_ram_bytes: int
    context_tokens: int
    fits_vram: bool
    fits_ram: bool
    cpu_fallback: bool
    exhaustion_strategy: str
    notes: tuple[str, ...]

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class CompatibilityReport:
    model_id: str
    compatible: bool
    reasons: tuple[str, ...]
    plan: OffloadPlan | None

    def to_dict(self) -> dict:
        payload = asdict(self)
        if self.plan is not None:
            payload["plan"] = self.plan.to_dict()
        return payload


def _weight_bytes(model: ModelFootprint) -> int:
    if model.artifact_bytes is not None:
        return model.artifact_bytes
    params = model.moe_active_param_billions or model.parameter_billions
    return int(params * 1e9 * Q4_BYTES_PER_PARAM)


def _kv_bytes(model: ModelFootprint, layers_on_gpu: int) -> int:
    layers = max(0, min(layers_on_gpu, model.layer_count))
    return int(model.context_tokens * layers * KV_BYTES_PER_TOKEN_PER_LAYER)


def plan_offload(
    model: ModelFootprint,
    report: NvidiaGpuReport,
    *,
    system_ram_available: int | None,
    host_reserve_gib: int = HOST_RESERVE_GIB,
    prefer_gpu: bool = True,
) -> OffloadPlan:
    """Recommend GPU layers given measured (or fixture) VRAM and system RAM."""
    notes: list[str] = []
    weights = _weight_bytes(model)
    ram_budget = None
    if system_ram_available is not None:
        ram_budget = max(0, system_ram_available - host_reserve_gib * GiB)

    if not report.available or not report.devices or not prefer_gpu:
        ram_need = weights + _kv_bytes(model, 0) + RUNTIME_OVERHEAD_MIB * MiB
        fits_ram = ram_budget is None or ram_need <= ram_budget
        notes.append("CPU-only plan; GPU unavailable or disabled.")
        return OffloadPlan(
            model_id=model.model_id,
            recommended_gpu_layers=0,
            total_layers=model.layer_count,
            estimated_vram_bytes=0,
            estimated_ram_bytes=ram_need,
            context_tokens=model.context_tokens,
            fits_vram=True,
            fits_ram=fits_ram,
            cpu_fallback=True,
            exhaustion_strategy="cpu_only",
            notes=tuple(notes),
        )

    device = max(
        report.devices,
        key=lambda item: item.dedicated_vram_free_mib or item.dedicated_vram_total_mib or 0,
    )
    free_mib = device.dedicated_vram_free_mib
    if free_mib is None:
        free_mib = device.dedicated_vram_total_mib
    if free_mib is None:
        notes.append("VRAM unknown; refusing GPU offload.")
        return plan_offload(
            model, NvidiaGpuReport(False, None, None, None), system_ram_available=system_ram_available,
            host_reserve_gib=host_reserve_gib, prefer_gpu=False,
        )

    usable_mib = max(0, free_mib - VRAM_SAFETY_MIB)
    # Binary search layers that fit in usable VRAM.
    low, high, best = 0, model.layer_count, 0
    best_vram = 0
    while low <= high:
        mid = (low + high) // 2
        # Approximate: proportional weight share on GPU + KV for those layers.
        share = weights * mid / max(model.layer_count, 1)
        vram = int(share + _kv_bytes(model, mid) + RUNTIME_OVERHEAD_MIB * MiB)
        if vram <= usable_mib * MiB:
            best = mid
            best_vram = vram
            low = mid + 1
        else:
            high = mid - 1

    cpu_layers = model.layer_count - best
    cpu_share = weights * cpu_layers / max(model.layer_count, 1)
    ram_need = int(cpu_share + _kv_bytes(model, 0) + RUNTIME_OVERHEAD_MIB * MiB)
    fits_ram = ram_budget is None or ram_need <= ram_budget
    fits_vram = best_vram <= usable_mib * MiB
    cpu_fallback = best == 0 or not fits_vram
    if best == 0:
        strategy = "cpu_fallback_on_vram_exhaustion"
        notes.append("No layers fit in free VRAM after safety margin; use CPU.")
    elif best < model.layer_count:
        strategy = "hybrid_offload_with_cpu_remainder"
        notes.append(f"Offload {best}/{model.layer_count} layers; remainder on CPU.")
    else:
        strategy = "full_gpu_with_oom_fallback_to_cpu"
        notes.append("Full GPU offload estimated; on OOM fall back to CPU plan.")

    if not model.dense and model.moe_active_param_billions:
        notes.append(
            f"MoE active params ~{model.moe_active_param_billions}B; "
            "artifact size still dominates VRAM residency."
        )

    return OffloadPlan(
        model_id=model.model_id,
        recommended_gpu_layers=best,
        total_layers=model.layer_count,
        estimated_vram_bytes=best_vram,
        estimated_ram_bytes=ram_need,
        context_tokens=model.context_tokens,
        fits_vram=fits_vram or best > 0,
        fits_ram=fits_ram,
        cpu_fallback=cpu_fallback,
        exhaustion_strategy=strategy,
        notes=tuple(notes),
    )


def budget_context_tokens(
    *,
    layer_count: int,
    gpu_layers: int,
    vram_free_bytes: int | None,
    ram_budget_bytes: int | None,
    weight_bytes_on_gpu: int,
    weight_bytes_on_cpu: int,
    max_context: int = 8192,
) -> int:
    """Return a conservative context length that fits remaining memory pools."""
    limits = [max_context]
    if vram_free_bytes is not None and gpu_layers > 0:
        remain = max(0, vram_free_bytes - weight_bytes_on_gpu - RUNTIME_OVERHEAD_MIB * MiB - VRAM_SAFETY_MIB * MiB)
        per_token = max(1, gpu_layers * KV_BYTES_PER_TOKEN_PER_LAYER)
        limits.append(remain // per_token)
    if ram_budget_bytes is not None:
        remain = max(0, ram_budget_bytes - weight_bytes_on_cpu - RUNTIME_OVERHEAD_MIB * MiB)
        # CPU-side KV for non-offloaded layers only.
        cpu_layers = max(0, layer_count - gpu_layers)
        per_token = max(1, max(cpu_layers, 1) * KV_BYTES_PER_TOKEN_PER_LAYER)
        limits.append(remain // per_token)
    return int(max(256, min(limits)))


def report_compatibility(
    model: ModelFootprint,
    report: NvidiaGpuReport,
    *,
    system_ram_available: int | None,
    min_context: int = 2048,
) -> CompatibilityReport:
    plan = plan_offload(model, report, system_ram_available=system_ram_available)
    reasons: list[str] = []
    ok = True
    if not plan.fits_ram and plan.recommended_gpu_layers == 0:
        ok = False
        reasons.append("Insufficient system RAM for CPU fallback under host reserve.")
    if plan.context_tokens < min_context:
        ok = False
        reasons.append(f"Requested context {plan.context_tokens} below minimum {min_context}.")
    if report.available and plan.recommended_gpu_layers == 0:
        reasons.append("GPU present but offload not recommended; CPU path may still work.")
    if ok and not reasons:
        reasons.append("Estimated fit within separated RAM/VRAM budgets.")
    return CompatibilityReport(model.model_id, ok, tuple(reasons), plan)


def rtx_4060_reference_profile() -> NvidiaGpuReport:
    """Synthetic profile for the documented secondary host (not live verification)."""
    from indus.gpu.detect import NvidiaDevice

    device = NvidiaDevice(
        index=0,
        name="NVIDIA GeForce RTX 4060",
        uuid="GPU-FIXTURE-4060",
        dedicated_vram_total_mib=8188,
        dedicated_vram_used_mib=200,
        dedicated_vram_free_mib=7988,
        driver_version="560.00",
        cuda_version="12.6",
    )
    return NvidiaGpuReport(
        available=True,
        nvidia_smi_path="fixture://nvidia-smi",
        driver_version="560.00",
        cuda_version="12.6",
        devices=(device,),
        errors=(),
        source="fixture-rtx4060",
        live_verified=False,
    )
