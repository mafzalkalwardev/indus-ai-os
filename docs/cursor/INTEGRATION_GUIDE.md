# Integration Guide — Cursor C001 → Codex Order 005

**Source branch:** `cursor/independent-engineering`  
**Target branch for draft PR:** `codex/order-005-intelligence`  
**Do not merge without Codex review. Do not modify PR #19.**

## New modules

| Path | Purpose |
| --- | --- |
| `backend/indus/gpu/` | NVIDIA detect, CUDA llama discovery, offload planning |
| `backend/indus/recommend/` | Hardware + benchmark-aware model recommendations |
| `benchmarks/` | Deterministic benchmark tasks, runner, reports, fixtures |
| `docs/cursor/` | Audit, GPU, benchmarks, voice, dashboard, C001 report |
| `tests/cursor/` | Independent fixture suites |

## Dependencies

- **No new runtime pip packages** required for GPU/benchmark/recommend (stdlib + existing stack).
- Dev: existing `pytest` / `httpx` / FastAPI TestClient.
- Optional future: CUDA llama.cpp build, whisper.cpp, Piper — **not** added to requirements.

## Configuration changes

- `pyproject.toml` `testpaths` includes `tests/cursor`; `pythonpath` includes `.` and `backend` for `benchmarks` imports.
- No `runtime-defaults.json` changes in C001.
- Host reserve remains **2 GiB** (RAM only).

## API changes

- **None wired** in this branch. Proposed later:
  - `GET /api/gpu/nvidia`
  - `POST /api/benchmarks/run` (owner-gated, fixture or local endpoint)
  - `POST /api/models/recommend`

## Security considerations

- GPU/benchmark code must not weaken owner auth, tool broker, or path confinement.
- Approval replay residual race in `ToolBroker.pending` is **COORDINATE** — fix under Codex ownership.
- Recommendations must not auto-download models (`download_requires_approval` stays true).
- Benchmark prompts are synthetic only.

## Test coverage

```text
.\.venv\Scripts\python.exe -m pytest -q tests\cursor
.\.venv\Scripts\python.exe -m benchmarks
```

Evidence classes: fixture-verified. Live GPU / live model / mic: pending.

## Known limitations

- Offload math is heuristic.
- Voice multilingual is documentation-only.
- Dashboard improvements are a report, not implemented UI.
- Recommendation catalog estimates are not substitute for measured GGUF metadata after import.

## Potential merge conflicts

| Area | Risk |
| --- | --- |
| `pyproject.toml` testpaths | Low–medium if Codex also edits |
| `docs/CURRENT_STATE.md` / CHANGELOG | Medium — C001 should not rewrite Codex narrative; keep evidence under `docs/cursor/` |
| `backend/indus/inference/managed.py` | Avoided |
| Frontend sources | Avoided |
| `os/debian/*` | Avoided |

## Recommended integration order

1. Merge/rebase C001 docs + `tests/cursor` + isolated packages (no behavior change).
2. Expose read-only GPU report API.
3. Wire recommend engine to Models page as advisory text.
4. Pin CUDA llama.cpp backend with same digest/verification discipline as CPU.
5. Owner-approved GPU layer offload in ManagedEngine.
6. Optional voice providers after model download authorization.
7. Dashboard unavailable-state copy (Codex UI owners).
