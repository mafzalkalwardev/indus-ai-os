# NVIDIA GPU Integration (C001)

**Status:** Modular provider implemented; **not** wired into `ManagedEngine`.  
**Live NVIDIA verification on development host:** not claimed unless `nvidia-smi` succeeds at runtime.  
**Target secondary host (design reference):** RTX 4060 (8 GB VRAM), 16 GB system RAM, i7 11th-gen.

## Module layout

| Path | Role |
| --- | --- |
| `backend/indus/gpu/detect.py` | nvidia-smi discovery, driver/CUDA version, dedicated VRAM total/used/free, multi-GPU |
| `backend/indus/gpu/runtime.py` | CUDA llama.cpp `--help` discovery |
| `backend/indus/gpu/offload.py` | Layer offload plan, context budget, compatibility, CPU fallback |
| `tests/cursor/test_gpu_provider.py` | Fixture tests (injected smi output / RTX 4060 reference profile) |

## Design rules

1. **RAM ≠ VRAM.** Hybrid estimates keep system RAM (with 2 GiB host reserve) and dedicated VRAM as separate pools.
2. **CPU path preserved.** Zero GPU layers remains a first-class plan.
3. **No driver/model installs** on the development host.
4. **Fixture vs live:** `NvidiaGpuReport.live_verified` is True only for unmocked live nvidia-smi success.
5. **OOM strategy:** plans encode `cpu_fallback_on_vram_exhaustion`, hybrid remainder, or full-GPU with CPU fallback note.

## RTX 4060 reference (fixture only)

`rtx_4060_reference_profile()` synthesizes ~8188 MiB total VRAM for planning tests. This is **not** live hardware verification.

## Integration steps (for Codex review)

1. Optionally expose `GET /api/gpu/nvidia` read-only report from `detect_nvidia()`.
2. Feed `plan_offload()` into model start UI as advisory `--n-gpu-layers` (owner-confirmed).
3. Keep ManagedEngine CPU launch path until CUDA runtime digest is pinned like the CPU backend.
4. Re-run memory admission using **both** RAM budget and VRAM free; never credit VRAM against the 2 GiB host RAM reserve.

## Known limitations

- Estimates use coarse bytes-per-param / KV heuristics; measure on the secondary GPU host before production claims.
- Available VRAM from nvidia-smi is point-in-time; race with other GPU users is possible.
- Multiple GPUs: planner currently uses the device with largest free VRAM.
- CUDA toolkit presence ≠ working llama.cpp CUDA build; runtime discovery checks `--help` hints only.
