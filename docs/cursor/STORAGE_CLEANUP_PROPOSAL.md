# Storage cleanup proposal (read-only audit)

**Audited:** 2026-12-11 (Host A). **No deletions performed.** Owner approval required before any removal.

## Host free space

| Volume | Free | Total | Policy floor |
|--------|------|-------|--------------|
| C: | 12.73 GB | 182 GB | Keep ≥10 GiB free |
| D: | 30.03 GB | 293 GB | Keep ≥10 GiB free |

Usable headroom after 10 GiB reserve: **~2.7 GB on C**, **~20 GB on D**.

## Inventory (measured)

| Path | Size | Regenerable? | Notes |
|------|------|--------------|-------|
| `D:\INDUS\indus-ai-os\dist\` | **1115 MiB** | Yes (package rebuild / CI) | Dominant local consumer |
| `D:\INDUS\indus-ai-os\dist\order-005\` ~14 MiB RC dirs (52) | **~741 MiB** | Yes | Duplicate unpublished RC zips/stages |
| `D:\INDUS\indus-ai-os\dist\order-005\` ~3.5 MiB RC dirs (26) | **~91 MiB** | Yes | Older RC candidates |
| `D:\INDUS\indus-ai-os\dist\order-005\rc26-…` + offline stages | **~160+ MiB** | Partial | Larger offline stages |
| `D:\INDUS\indus-ai-os\runtime-data\` | **114.5 MiB** | Partial | Mostly `order-004` runtime artifacts; do not delete if Stories260K/pinned runtime still needed |
| `D:\INDUS\indus-ai-os\frontend\node_modules\` | **95.1 MiB** | Yes (`npm ci`) | Safe if dashboard build can use CI artifact |
| `D:\INDUS\indus-ai-os\build\` | **39.5 MiB** | Yes | Build intermediates |
| `D:\INDUS\indus-ai-os\.venv\` | **54.4 MiB** | Yes | Keep for local Codex tip work |
| `D:\INDUS\indus-cursor\.venv\` | **54.4 MiB** | Yes | Keep for Cursor worktree |
| `D:\Codex-work\` | **668.6 MiB** | Unknown / mixed | Separate project (`agentline-gateway-ui` etc.); **not INDUS** — owner decides |
| `D:\spectrum codex\` | **512 MiB** | Unknown | Separate tree — owner decides |
| `C:\Users\pc\AppData\Local\Temp\` | **464.6 MiB** | Mostly yes | OS/temp; selective cleanup only |
| `C:\Users\pc\.cache\` | **362.9 MiB** | Mostly yes | Tool caches |
| `C:\Users\pc\AppData\Local\npm-cache\` | **290.7 MiB** | Yes | npm cache |
| GitHub Actions caches (remote) | **~636 MiB** (19 entries) | Yes | Mostly duplicate npm caches; reclaim via `gh cache delete` |

Worktrees: `D:\INDUS\indus-ai-os` (`codex/order-005-intelligence`), `D:\INDUS\indus-cursor` (`cursor/*`). Shared git objects; cursor `.git` is linked.

## Recommended cleanup tiers (approval gates)

### Tier A — safest INDUS regenerable (~800–900 MiB on D)

Keep newest verified RC29 pair + one preferred historical digest; remove older duplicate `dist/order-005/rc*` directories that are already recorded by SHA-256 in docs.

**Consequence:** Local offline re-verify of old RCs needs re-download from nowhere (unpublished) or rebuild. Digests remain in docs/CI history.

**Do not remove:** RC29 final archives if still the current candidate; anything under `knowledge/`, `branding/`, source trees.

### Tier B — build/cache (~190 MiB local + optional C:)

- `D:\INDUS\indus-ai-os\build\` (~40 MiB)
- `D:\INDUS\indus-ai-os\frontend\node_modules\` (~95 MiB) after confirming CI dashboard artifact path
- Optional: prune `C:\Users\pc\AppData\Local\npm-cache` / Temp after closing apps

**Consequence:** Next local dashboard build needs `npm ci` (~network). Tests/packaging still work via CI.

### Tier C — remote Actions caches (~600 MiB quota)

Delete stale duplicate npm caches via GitHub UI/`gh cache delete`. Does not free Host A disk; frees Actions cache quota.

### Tier D — owner-only non-INDUS (large)

`D:\Codex-work` (~669 MiB), `D:\spectrum codex` (~512 MiB): **out of INDUS scope**. Propose only if owner confirms unused.

### Do not delete without explicit review

- `runtime-data/order-004` (pinned inference fixture/runtime)
- Active `.venv` directories while developing
- Any path outside `D:\INDUS` not listed and approved
- Git history / worktrees

## External SSD plan

Preserved unchanged: `docs/cursor/FINAL_DEPLOYMENT_CHECKLIST.md`, `HOST_B_LIVE_ACCEPTANCE.md`, `ACQUISITION_PROFILES.json`, PR #26. Acquisition still gated on owner external SSD + profile approval.
