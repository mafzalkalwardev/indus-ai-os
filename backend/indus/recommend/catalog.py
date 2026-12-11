"""Curated candidate metadata. Sizes/licenses checked against public model cards.

No downloads are performed. Values are planning estimates for recommendation only.
Sources consulted conceptually: Hugging Face model cards for Qwen2.5, Llama 3.2,
DeepSeek-R1-Distill, Gemma 2, and Mistral Instruct families (as of documentation date).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ModelCandidate:
    model_id: str
    family: str  # qwen | llama | deepseek | gemma | mistral
    parameter_billions: float
    quantization: str
    artifact_bytes_estimate: int
    layer_count: int
    context_tokens: int
    license: str
    architecture: str  # dense_small | dense_large | moe
    coding: float
    reasoning: float
    multilingual: float
    tool_calling: float
    runtime: str  # llama.cpp-gguf
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# Estimates for Q4_K_M-class GGUF footprints; not live measurements.
CANDIDATES: tuple[ModelCandidate, ...] = (
    ModelCandidate(
        "qwen2.5-0.5b-instruct-q4",
        "qwen",
        0.5,
        "Q4_K_M",
        400_000_000,
        24,
        32768,
        "Apache-2.0",
        "dense_small",
        coding=0.45,
        reasoning=0.40,
        multilingual=0.70,
        tool_calling=0.50,
        runtime="llama.cpp-gguf",
        notes="Routine chat on 8–16 GiB RAM hosts.",
    ),
    ModelCandidate(
        "qwen2.5-3b-instruct-q4",
        "qwen",
        3.0,
        "Q4_K_M",
        2_000_000_000,
        36,
        32768,
        "Apache-2.0",
        "dense_small",
        coding=0.65,
        reasoning=0.60,
        multilingual=0.75,
        tool_calling=0.65,
        runtime="llama.cpp-gguf",
        notes="Balanced small coder when RAM/VRAM allow.",
    ),
    ModelCandidate(
        "qwen2.5-7b-instruct-q4",
        "qwen",
        7.0,
        "Q4_K_M",
        4_400_000_000,
        28,
        32768,
        "Apache-2.0",
        "dense_large",
        coding=0.78,
        reasoning=0.72,
        multilingual=0.80,
        tool_calling=0.75,
        runtime="llama.cpp-gguf",
        notes="Difficult coding/reasoning on 16 GiB+ or GPU offload.",
    ),
    ModelCandidate(
        "llama-3.2-1b-instruct-q4",
        "llama",
        1.0,
        "Q4_K_M",
        800_000_000,
        16,
        128000,
        "Llama-3.2",
        "dense_small",
        coding=0.50,
        reasoning=0.48,
        multilingual=0.55,
        tool_calling=0.55,
        runtime="llama.cpp-gguf",
    ),
    ModelCandidate(
        "llama-3.2-3b-instruct-q4",
        "llama",
        3.0,
        "Q4_K_M",
        2_000_000_000,
        28,
        128000,
        "Llama-3.2",
        "dense_small",
        coding=0.62,
        reasoning=0.60,
        multilingual=0.58,
        tool_calling=0.62,
        runtime="llama.cpp-gguf",
    ),
    ModelCandidate(
        "deepseek-r1-distill-qwen-7b-q4",
        "deepseek",
        7.0,
        "Q4_K_M",
        4_400_000_000,
        28,
        32768,
        "MIT",
        "dense_large",
        coding=0.80,
        reasoning=0.85,
        multilingual=0.60,
        tool_calling=0.55,
        runtime="llama.cpp-gguf",
        notes="Reasoning-heavy tasks; verify distill license/terms before use.",
    ),
    ModelCandidate(
        "gemma-2-2b-it-q4",
        "gemma",
        2.0,
        "Q4_K_M",
        1_600_000_000,
        26,
        8192,
        "Gemma",
        "dense_small",
        coding=0.55,
        reasoning=0.58,
        multilingual=0.50,
        tool_calling=0.45,
        runtime="llama.cpp-gguf",
    ),
    ModelCandidate(
        "mistral-7b-instruct-q4",
        "mistral",
        7.0,
        "Q4_K_M",
        4_400_000_000,
        32,
        32768,
        "Apache-2.0",
        "dense_large",
        coding=0.72,
        reasoning=0.70,
        multilingual=0.65,
        tool_calling=0.70,
        runtime="llama.cpp-gguf",
    ),
    ModelCandidate(
        "qwen2.5-moe-a3b-q4",
        "qwen",
        3.0,
        "Q4_K_M",
        5_500_000_000,
        48,
        32768,
        "Apache-2.0",
        "moe",
        coding=0.74,
        reasoning=0.70,
        multilingual=0.78,
        tool_calling=0.70,
        runtime="llama.cpp-gguf",
        notes="MoE: artifact larger than active params; VRAM residency still high.",
    ),
)
