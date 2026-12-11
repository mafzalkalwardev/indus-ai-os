# Model Benchmark Framework (C001)

**Location:** `benchmarks/`  
**Verification:** Fixture/synthetic endpoints only on the development host.  
**Live inference benchmarks:** pending authorized model + hardware.

## Capabilities measured

Startup time, TTFT, prompt/generation speed, RAM, VRAM, peak memory, context capacity, task completion time, structured output accuracy, tool-selection accuracy, coding correctness, reasoning accuracy, instruction following, multilingual quality, error recovery, success rate.

## Task categories

General conversation, Python, JavaScript, debugging, mathematics, JSON generation, tool selection, multi-step planning, document summarization, error recovery — including English, Urdu, and Sindhi synthetic prompts.

## Architectures compared

Fixture suite compares `dense_small`, `dense_large`, and `moe` endpoints. Larger models are **not** assumed better; ranking consumes measured scores in `indus.recommend`.

## Usage

```text
.\.venv\Scripts\python.exe -m benchmarks
```

Writes `benchmarks/output/benchmark-results.json` and `.md` (gitignored output optional).

## Safety

Synthetic data only. No business records. No paid APIs. No automatic model downloads.
