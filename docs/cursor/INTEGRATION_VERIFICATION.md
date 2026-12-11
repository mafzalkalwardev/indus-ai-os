# Integration Verification (Codex ↔ Cursor)

## Policy

- Inspect Codex remote tip; **do not modify** Codex workspace or force-merge to Codex branches.
- Use a disposable git worktree, then delete it.
- Preserve PR chain #20 → #21 → #22 → #23 → Mission 002 PR.

## Exact commands

```text
git fetch origin
.\.venv\Scripts\python.exe scripts\cursor\integration_verify.py --codex-ref origin/codex/order-005-intelligence --cursor-ref HEAD
```

Manual equivalent:

```text
git fetch origin
git worktree add --detach runtime-data\integration-workspace origin/codex/order-005-intelligence
git -C runtime-data\integration-workspace merge --no-edit --no-ff <cursor-sha>
set PYTHONPATH=runtime-data\integration-workspace\backend;runtime-data\integration-workspace
.\.venv\Scripts\python.exe -m pytest -q tests\cursor
git worktree remove --force runtime-data\integration-workspace
```

## Rollback

1. `git merge --abort` inside the worktree if merge fails.
2. `git worktree remove --force runtime-data\integration-workspace`
3. Confirm `git status` on Codex and Cursor branches unchanged for Codex refs.

## Expected conflict classes

- `pyproject.toml` / version bumps
- Docs under `docs/` overlapping Order 005 reports
- Unlikely Python package path collisions if Cursor packages stay under new namespaces

## PR merge sequence (owner-gated, not automatic)

1. Codex PR #19 lands or remains authoritative for core.
2. Cursor #20 → #21 → #22 → #23 → Mission 002.
3. Re-run disposable integration after each land.
4. Wire FastAPI routes only with Codex review + feature flags.
