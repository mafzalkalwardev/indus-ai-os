# Final deployment checklist — Artifact acquisition + Host B

**No large downloads until the owner approves profile, destination, and storage.**

## Pre-download (ready now)

- [x] `deploy/artifacts/ARTIFACT_MANIFEST.json` v2 with upstream URLs / licenses / sizes
- [x] Trusted SHA-256 only where published (Git LFS oids, git-for-windows, nodejs SHASUMS); null otherwise
- [x] `deploy/artifacts/ACQUISITION_PROFILES.json` — MINIMAL / HOST_B / EXTENDED / COMPUTE_MESH with byte totals
- [x] `scripts/cursor/acquire_artifacts.py` — plan / acquire / verify; resumable; no overwrite; storage admission
- [x] EXTENDED forbidden on Host A internal paths
- [x] Continuation package `approved: false`, `grants_execution: false`
- [x] Production path rejects fixture agents (`production_fixture_forbidden`)
- [x] Owner commands: acquire / verify / diagnose

## Owner approval gate (do not skip)

1. Review profile plan output (exact sizes):
   ```text
   python scripts\cursor\acquire_artifacts.py plan --profile HOST_B
   ```
2. Choose external SSD path (example `E:\INDUS`). Confirm free space ≥ profile `bytes_storage_recommended` **plus** 10 GiB reserve.
3. Approve verbally/in writing: profile name, destination, and storage.

## Acquisition (after approval only)

```text
set INDUS_SSD_ROOT=E:\INDUS
python scripts\cursor\acquire_artifacts.py acquire --profile HOST_B --ssd-root %INDUS_SSD_ROOT% --approve-profile --i-understand-storage
```

Or: `deploy\ssd\launchers\indus-acquire.cmd acquire --profile HOST_B --ssd-root E:\INDUS --approve-profile --i-understand-storage`

Then build wheelhouse (local, not a remote blob):

```text
python launchers\offline_runtime.py prepare --wheelhouse %INDUS_SSD_ROOT%\toolchains\wheelhouse
```

Extract zip toolchains into their `extract_to` directories; copy app tree to `%INDUS_SSD_ROOT%\app` if not already present.

## Verify

```text
set INDUS_SSD_ROOT=E:\INDUS
deploy\ssd\launchers\indus-verify-artifacts.cmd --profile HOST_B
```

## Diagnose

```text
set INDUS_SSD_ROOT=E:\INDUS
set INDUS_ROOT=%INDUS_SSD_ROOT%\app
deploy\ssd\launchers\indus-diagnose.cmd
```

## Profile storage summary (planning)

| Profile | Known downloads | Recommended free | Intelligence claim |
|---------|-----------------|------------------|--------------------|
| MINIMAL_TECHNICAL | ~61 MB tools | ~0.6 GB | **No** — technical verification only |
| MINIMAL | ~551 MB | ~1.2 GB | Yes (0.5B chat) |
| HOST_B | ~7.19 GB | ~12 GB | Yes (chat 3B + coder 7B) |
| EXTENDED | ~15.2 GB | ~22 GB (external SSD only) | Yes |
| COMPUTE_MESH | ~82 MB | ~0.6 GB | Worker tools; models optional |

External SSD acquisition plan remains authoritative when hardware is available. Without an external SSD, use Host A technical verification + GitHub CI; do not download HOST_B/EXTENDED libraries onto Host A internal storage.

## Host B live acceptance (after artifacts verified)

See exact commands in `HOST_B_LIVE_ACCEPTANCE.md` (updated model paths).

## Must remain true

- Continuation unapproved unless owner creates approval sidecar
- No fixture agents on `INDUS_PRODUCTION=1` / `--require-live`
- No disk format / bootloader changes
- No EXTENDED models on Host A internal SSD
