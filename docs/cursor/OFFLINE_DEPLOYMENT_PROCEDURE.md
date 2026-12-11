# Offline Deployment Procedure

## On a networked build host (authorized)

1. Checkout acquisition-prep branch (or merged PR).
2. Review profiles: `python scripts/cursor/acquire_artifacts.py profiles`
3. Plan exact sizes: `python scripts/cursor/acquire_artifacts.py plan --profile HOST_B`
4. After owner approves profile + external SSD path + storage:
   ```text
   python scripts/cursor/acquire_artifacts.py acquire --profile HOST_B --ssd-root <EXTERNAL>\INDUS --approve-profile --i-understand-storage
   ```
5. Build wheelhouse: `python launchers/offline_runtime.py prepare --wheelhouse <SSD>/toolchains/wheelhouse`
6. Extract zip toolchains into their `extract_to` paths from `ARTIFACT_MANIFEST.json`.
7. `python scripts/cursor/independent_engineer.py ssd-init --ssd-root <SSD>\INDUS` (if available).
8. Sync app → `<SSD>\INDUS\app` (exclude secrets; keep knowledge).
9. Copy `deploy/ssd/launchers` → `<SSD>\INDUS\launchers`.
10. Verify: `python scripts/cursor/acquire_artifacts.py verify --ssd-root <SSD>\INDUS --profile HOST_B`
11. Eject safely. Never place EXTENDED models on Host A internal SSD.

## On Host B (may be offline)

1. Connect SSD; note drive letter (e.g. `E:`).
2. `set INDUS_SSD_ROOT=E:\INDUS` && `set INDUS_ROOT=%INDUS_SSD_ROOT%\app`.
3. `launchers\indus-diagnose.cmd`.
4. Start inference; run engineer with `--require-live` (see `HOST_B_LIVE_ACCEPTANCE.md`).
5. Shutdown via `indus-shutdown.cmd`; backup `data\`.

## Drive letter change

Re-set `INDUS_SSD_ROOT` / `INDUS_ROOT`; run `independent_engineer.py migrate --ssd-root ...`. Paths are relative to env vars, not hardcoded `D:`.
