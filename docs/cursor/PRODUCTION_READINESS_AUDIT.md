# Production Readiness Audit — Mission 002

**Branch:** `cursor/continuous-mission-002`  
**Base:** Mission 001 `8f2dd98`  
**Inventory:** `docs/cursor/CAPABILITY_INVENTORY.json`

## Executive finding

Most C001–C020 Cursor modules are **real library code with tests**, but they were **not connected to `indus.main` / FastAPI**. Passing unit tests did not mean production accessibility. Mission 002 adds an owner CLI + `indus.handover` pipeline as the interim real execution path and fixes a mesh enrollment design flaw.

## Module-by-module

| Module | Implemented? | Scaffold? | App-wired? | Real path? | Fixture-dependent? | Without Codex/Cursor IDE? |
|--------|--------------|-----------|------------|------------|--------------------|---------------------------|
| `indus.gpu` | Yes | No | No | CLI diagnose | Live optional | Yes |
| `indus.recommend` / `model_routing` | Yes | No | No | CLI models | Catalog only | Yes |
| `indus.toolchain` | Yes | Partial package | No | CLI manifest | No | Yes if tools present |
| `indus.repo_intel` | Yes | No | Via autodev | Pipeline | No | Yes |
| `indus.autodev` | Yes | No | Via pipeline | engineer CLI | Tests use fixture; prod rejects | Needs local model for live |
| `permanent_knowledge` | Yes | No | Via pipeline | Yes | No | Yes |
| `experience` | Yes | No | Via pipeline | Yes | No | Yes |
| `skills` | Yes | Composition new | No | Library | No | Yes |
| `mesh` + worker | Yes | Service mode scaffold | No | process_runtime / --demo | No | Yes (loopback) |
| `startup_intel` | Yes | No | Via pipeline | Yes | No | Yes |
| `workflows` / `voice_vision` / `control_adapters` | Partial | Mostly | No | Adapters/docs | Yes | Limited |
| `security_review` | Yes | No | Tests/CLI | Suite | Fixture adversarial | Yes |
| Acceptance harness | Yes | No | CLI | Yes | Fixture default | Live needs Host B |

## Defects repaired in Mission 002

1. **Live plan canned fallback** — `run_development_loop` no longer substitutes a deterministic plan when `agent.live` is True.
2. **Mesh enrollment** — expected secret is master-owned; workers cannot self-approve by passing the same string twice.
3. **Disconnected modules** — `EngineeringPipeline` + `independent_engineer.py` connect health → hardware → continuation → routing → autodev → experience → recovery.
4. **Production fixture gate** — pipeline refuses fixture agents unless `--allow-fixture` (tests only).
5. **OpenAI-compatible URL join** — supports base URLs with or without `/v1`.

## Remaining gaps (honest)

- Not mounted in Codex FastAPI/dashboard (`APP_WIRED=false`).
- Live intelligence **not** verified on this host.
- Voice/vision still research/plan; no model downloads.
- SSD physical population and Host B live run require owner authorization.
- Disposable Codex↔Cursor merge may hit conflicts — see `INTEGRATION_VERIFICATION.md`.
