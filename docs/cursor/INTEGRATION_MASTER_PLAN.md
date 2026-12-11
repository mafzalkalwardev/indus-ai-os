# Integration Master Plan

## PR chain (do not auto-merge)

1. **PR #19** — Codex active development (`codex/order-005-intelligence`). Authoritative for ManagedEngine, dashboard, goals, vault, lifecycle.
2. **PR #20** — Cursor C001 (`cursor/independent-engineering`): GPU advisory, recommend, benchmarks.
3. **PR #21** — Cursor C002 (`cursor/c002-autonomous-engineering`): toolchain, repo_intel, autodev, SE harness.
4. **PR #22** — Cursor C003 (`cursor/c003-permanent-intelligence`): permanent knowledge, experience, skills, mesh, worker, startup intel.
5. **Continuous** — `cursor/continuous-mission-001` based on C003 tip; draft PR targets C003 branch.

## Overlap map

| Cursor surface | Codex overlap | Strategy |
|----------------|---------------|----------|
| `indus.gpu` / offload | ManagedEngine / hardware | Advisory only until Codex wires |
| `indus.recommend` | dashboard model UX | Adapter / feature flag |
| `indus.autodev` | `indus.developer`, goal_planner | Isolated filesystem loop |
| `indus.permanent_knowledge` | `indus.knowledge` FTS | Separate store; never execution authority |
| `indus.control_adapters` | dashboard React | Documented panels; no Codex file edits |
| Desktop/browser | windows_desktop, tools browser | Extend missing only after inspect; avoid duplicate |
| Mesh | none yet | Isolated; loopback default |

## Integration sequence (owner-gated merges)

1. Land C001 after Codex review of GPU advisory APIs.
2. Land C002; keep SE projects under `benchmarks/se`.
3. Land C003; confirm knowledge/mesh do not mutate vault/permissions.
4. Land continuous mission; enable feature flags gradually (`docs` + `indus.integration.flags`).
5. Wire ManagedEngine GPU offload only with Codex coordination.
6. Dashboard: consume `build_control_center_snapshot()` JSON via adapters.

## Compatibility checks

- Module health: `check_cursor_modules()` — import + public API.
- Feature flags default off for mutating surfaces.
- DB: permanent knowledge SQLite isolated from Codex knowledge DB.
- Logging: `unified_log()` structured dicts.
- Error handling: mesh/skills raise typed security errors; workflows deny sensitive actions without approval.

## Blockers to document, not force

- Codex dashboard ownership (C018).
- Host B / multi-node for live mesh and distributed inference.
- Live model acceptance on Host A (RAM).
