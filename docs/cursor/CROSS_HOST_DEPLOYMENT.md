# Cross-Host Deployment (C002)

## Host profiles

| Host | CPU | RAM | GPU | Role |
| --- | --- | --- | --- | --- |
| A | i7-1165G7 | 8 GB | Iris Xe (shared) | Light / CPU-only; small models |
| B | i7-14700 (20c/28t) | 16 GB DDR5 | RTX 4060 8 GB + UHD 770 | Coding models + CUDA offload |
| Future | larger | larger | larger | Escalate via recommend engine |
| Media | — | — | — | 1 TB external SSD portable root |

## Adaptation

1. `indus.hardware.probe` + 2 GiB host RAM reserve  
2. `indus.gpu.detect` (VRAM separate from RAM)  
3. `indus.recommend` + C001 benchmarks  
4. `indus.toolchain.discover` for missing host tools  

## RTX 4060 deployment prep (no downloads on Host A)

See model table in `C002_REPORT.md`. On Host B after owner authorization:

1. Install/verify NVIDIA driver (do not disable security software).  
2. Place pinned CUDA llama.cpp under `{INDUS_ROOT}/runtime/llama-cuda`.  
3. Import authorized GGUF into `home/models` via existing owner import API.  
4. Run advisory offload plan from `indus.gpu.plan_offload`.  
5. Start local server; run Level-1 harness with `--live`.  
6. Run SE suite + `python -m benchmarks` for regressions.

## Portability harness

```text
.\.venv\Scripts\python.exe scripts\cursor\portability_harness.py
```

Physical move / external SSD / dual-host acceptance: **pending**.
