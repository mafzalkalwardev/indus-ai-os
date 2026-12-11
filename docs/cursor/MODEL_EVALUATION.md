# Model candidate evaluation (official GGUF)

Researched against official Hugging Face `Qwen/*-GGUF` repositories. SHA-256 values are Git LFS oids from those official pointers — not invented digests.

| Candidate | Official GGUF | Profile | Host B (RTX 4060 8GB) | Notes |
|-----------|---------------|---------|------------------------|-------|
| Qwen2.5-0.5B-Instruct | Yes (`Qwen/Qwen2.5-0.5B-Instruct-GGUF`) | MINIMAL | Fits (CPU/GPU) | Smallest supported conversational model |
| Qwen2.5-1.5B-Instruct | Yes | EXTENDED | Fits | Optional mid chat |
| Qwen2.5-3B-Instruct | Yes | HOST_B | Fits (~3 GB VRAM Q4) | Default Host B chat |
| Qwen3-4B | Yes (`Qwen/Qwen3-4B-GGUF`) | EXTENDED | Fits | Reasoning; confirm Qwen3 chat template |
| Qwen2.5-Coder-7B-Instruct | Yes | HOST_B | Fits with offload | Primary coding model |
| Qwen3-8B | Yes | EXTENDED | Tight; GPU+CPU offload | Reasoning extended |
| Qwen3.5-9B | **No official GGUF** | Excluded | N/A | Third-party only; NOT_IN_PROFILE |
| Qwen2.5-Coder-14B-Instruct | Yes | EXTENDED | Marginal (heavy offload) | Conditional suitability |
| Qwen4-35B-A3B | Weights exist; not Host B coding | RESEARCH_ONLY | Unsuitable for acceptance | Multimodal MoE; future research |

## Selection rules

- Prefer official `Qwen/*-GGUF` Q4_K_M single-file artifacts.
- Do not treat third-party GGUF as interchangeable authenticity for Qwen3.5-9B.
- Keep 2 GiB host RAM reserve when planning concurrent loads.
- Do not download EXTENDED library onto Host A internal SSD.
