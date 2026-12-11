# Distributed Inference Research (C003)

Status: **research / compatibility matrix** — no live distributed inference claimed.

## Systems reviewed (public docs / known characteristics)

| System | Win/Linux | CUDA / 4060 | Quant GGUF | Sharding | Notes |
| --- | --- | --- | --- | --- | --- |
| llama.cpp RPC | Linux strong; Windows possible with builds | CUDA builds exist | Yes | Layer/RPC split | Experimental; do not expose to untrusted nets |
| Exo | Mixed; macOS-origin; Linux evolving | Varies | Depends backend | Cluster MLX/others | Verify current official support before use |
| Ray | Linux primary; Windows limited | Yes via PyTorch | Not GGUF-native | Actors/tasks | Heavyweight ops stack |
| PyTorch Distributed | Linux preferred | Yes | Not GGUF | Tensor/pipeline | Training/serving oriented |
| vLLM | Linux | Yes | Limited vs GGUF | TP/PP | High VRAM servers typical |
| gRPC transport | Both | N/A | N/A | Transport only | Pair with authenticated mTLS |

## RTX 4060 multi-node notes

- Four × 8 GB = 32 GB **physical** VRAM aggregate, **not** a unified 32 GB pool.
- RPC/pipeline overhead, KV placement, and interconnect (1 GbE) dominate feasibility.
- Prefer independent per-node workloads before sharding.
- Benchmark **two authorized nodes** before scaling claims.

## Licensing

Respect each stack’s license (MIT/Apache/GPL variants) and model card terms. No downloads performed in C003.
