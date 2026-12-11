# GitHub-hosted CI strategy (low-resource Host A)

## Observed usage (private repo)

- Workflow: `.github/workflows/python.yml` — Windows + Ubuntu pytest, dashboard build, Windows/Linux packaging, offline install, digest compare; Linux media tools job.
- Recent runs: Codex Order 005 and Cursor acquisition-prep pushes both green (e.g. run `48844093317` for PR #26).
- Actions caches: **19 caches ≈ 636 MiB**, mostly duplicate `node-cache-*-npm-*` entries (same lockfile hash repeated).
- Billing API: unavailable to this token (`404` on user/org billing endpoints). Treat minutes as **finite**; prefer push-triggered CI already in workflow over extra paid minutes.

## What CI should own while Host A is storage/RAM constrained

| Work | Host A | GitHub Actions |
|------|--------|----------------|
| Cursor unit/integration (`tests/cursor`) | Prefer local (fast, small) | Optional on push |
| Full Windows/Ubuntu suite + packaging | Avoid large local `dist/` churn | **Primary** |
| Dashboard typecheck/build | Skip local `node_modules` if possible | **Primary** (shared artifact) |
| Debian media / FFmpeg/OCR | Not available locally as Debian 13 | **Primary** (existing job) |
| Live GGUF / Host B acceptance | Blocked | Not suitable (no GPU model weights in CI) |
| Large artifact acquisition | Forbidden until owner SSD | Never |

## Limits / discipline

1. Do not add new matrix OS/Python combos without owner approval (minute cost).
2. Prefer `workflow_dispatch` for heavy one-off package rebuilds.
3. Reclaim duplicate Actions caches before expanding cache use.
4. Do not download models in CI; do not weaken 2 GiB / 10 GiB reserves in tests.
5. Disposable integration branch may push to trigger one verification run; avoid force-push storms.

## Recommended next CI use

After disposable merge branch is ready: one push of `cursor/low-resource-continuation` to validate Codex+Cursor combined suite on hosted runners — use existing workflow only.
