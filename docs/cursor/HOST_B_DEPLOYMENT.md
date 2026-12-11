# Host B Deployment Guide

**Status:** prepared commands only — do not execute remote wake, network boot, or unauthorized enrollment.

## Target profile

- Intel Core i7-14700 (20C/28T)
- 16 GB DDR5
- NVIDIA RTX 4060 8 GB + UHD 770
- 512 GB NVMe, Windows 11 Enterprise
- Ethernet available (authorization unverified)

## Prerequisites (owner)

1. Explicit authorization to install/run INDUS on Host B.
2. Copy of continuous-mission branch or release package.
3. Local GGUF model artifacts with verified manifests (no auto-download).
4. ≥10 GiB free disk; respect 2 GiB RAM reserve for host OS.
5. Optional: CUDA llama.cpp binary discovered via `indus.gpu.discover_cuda_llama` — no silent install.

## Suggested sequence (after authorization)

```text
# On Host B, from relocatable package or git checkout
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -e .
.\.venv\Scripts\python.exe -c "from indus.hardware import probe; from pathlib import Path; print(probe(Path('.')))"
.\.venv\Scripts\python.exe -c "from indus.gpu.detect import detect_nvidia; print(detect_nvidia(allow_live=True))"
.\.venv\Scripts\python.exe -m pytest -q tests\cursor
.\.venv\Scripts\python.exe -m benchmarks.acceptance.full_harness
# Live only when a local OpenAI-compatible endpoint is running:
.\.venv\Scripts\python.exe -m benchmarks.acceptance.full_harness --live --base-url http://127.0.0.1:PORT/v1 --model MODEL_ID
```

## Mesh notes

- Default: loopback / in-process simulated workers.
- Multi-process local workers: `indus.mesh.local_workers.run_local_process_pool`.
- Physical multi-node: enrollment secret, encrypted channel, and owner auth required.
- Wake-on-LAN / network boot: interfaces documented under portable worker docs; **do not activate** without explicit approval.

## RAM/VRAM guidance

- Prefer Q4/Q5 GGUF ≤7–8B dense or small MoE for 8 GB VRAM with headroom.
- Hybrid CPU/GPU offload via `indus.gpu.plan_offload` — do not claim unified VRAM across nodes.
