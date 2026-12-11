# Offline Deployment Procedure

## On a networked build host (authorized)

1. Checkout `cursor/portable-deployment-prep`.
2. `python -m venv .venv` && install requirements.
3. `python launchers/offline_runtime.py prepare --wheelhouse toolchains/wheelhouse` (or project path).
4. Review `acquire_artifacts.py list`; download **only** with `--approve-download`.
5. Record sha256 into `ARTIFACT_MANIFEST.json`.
6. `independent_engineer.py ssd-init --ssd-root <SSD>\INDUS`.
7. Robocopy/sync app → `<SSD>\INDUS\app` (exclude `.git` secrets if desired; keep knowledge).
8. Copy launchers → `<SSD>\INDUS\launchers`.
9. Place python/git/llama/models into toolchains & models.
10. `acquire_artifacts.py verify --ssd-root <SSD>\INDUS`.
11. Eject safely.

## On Host B (may be offline)

1. Connect SSD; note drive letter (e.g. `E:`).
2. `set INDUS_SSD_ROOT=E:\INDUS` && `set INDUS_ROOT=%INDUS_SSD_ROOT%\app`.
3. `launchers\indus-diagnose.cmd`.
4. Start inference; run engineer with `--require-live`.
5. Shutdown via `indus-shutdown.cmd`; backup `data\`.

## Drive letter change

Re-set `INDUS_SSD_ROOT` / `INDUS_ROOT`; run `independent_engineer.py migrate --ssd-root ...`. Paths are relative to env vars, not hardcoded `D:`.
