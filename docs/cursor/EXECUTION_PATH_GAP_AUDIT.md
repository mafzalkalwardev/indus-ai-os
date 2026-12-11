# Production execution path — gap audit (low-resource continuation)

**Branch:** `cursor/low-resource-continuation` (disposable Codex+Cursor merge)  
**Date:** 2026-12-11

## Connected (real path without IDE)

| Capability | Entry | Status |
|------------|-------|--------|
| Module health | `independent_engineer diagnose` | Connected |
| Technical verification (no models) | `diagnose --technical` | Connected |
| Hardware + 2 GiB / 10 GiB gates | diagnose / pipeline | Connected |
| Continuation gates | `continuation` + pipeline | `approved=false`, `grants_execution=false` |
| Live engineering | `engineer --require-live --base-url …` | Connected; Host A usually budget=0 |
| Fixture rejection | `production_fixture_forbidden` | Enforced |
| SSD layout / launchers | `deploy/ssd/launchers` | Present; SSD not populated |
| Acquisition plan/verify | `acquire_artifacts.py` | Connected; downloads owner-gated |

## Library-only / not FastAPI-wired

Feature flags default **off** (`indus.integration.flags`). Cursor packages (`gpu`, `autodev`, `mesh`, `skills`, `permanent_knowledge`, …) remain CLI/pipeline libraries unless Codex mounts them behind flags.

| Module | Mock/fixture risk | Gap |
|--------|-------------------|-----|
| `indus.gpu` | Live nvidia-smi optional | Advisory only via CLI |
| `indus.autodev` | Fixture agent tests-only | Needs local OpenAI-compatible server |
| `indus.mesh` | Simulated workers in demos | No production FastAPI mount |
| `workflows` / `voice_vision` / `control_adapters` | Plan/fixture heavy | Research / partial |
| Dashboard Cursor panels | Not mounted | Codex dashboard remains Order 005 tools |

## Mock / fixture boundaries (must stay)

- `--allow-fixture` forbidden under `INDUS_PRODUCTION` / `--require-live`
- SE `solution_edits.json` never production
- Live plan path: no canned plan substitution

## Missing runtime integration (blocked, not invented)

1. External SSD + HOST_B artifacts (owner has no external SSD yet).
2. Host A conversational inference (budget often zero after reserve; no Qwen GGUF).
3. FastAPI feature-flag wire-up of Cursor modules (coordinate with Codex; do not silent-merge).
4. Live Host B acceptance (see preserved `HOST_B_LIVE_ACCEPTANCE.md`).

## Low-resource operating mode

- Prefer `diagnose --technical` and `pytest tests/cursor` on Host A.
- Prefer GitHub Actions for packaging / Debian media / full matrix (`CI_INTEGRATION_STRATEGY.md`).
- Use `MINIMAL_TECHNICAL` acquisition profile for tool archives only — **never claim intelligence**.
- Keep full external SSD profiles (`MINIMAL`/`HOST_B`/`EXTENDED`) unchanged for future acquisition.
