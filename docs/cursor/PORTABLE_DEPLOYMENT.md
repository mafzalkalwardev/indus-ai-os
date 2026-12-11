# Portable Deployment — Final Preparation

**Branch:** `cursor/portable-deployment-prep`  
**Base:** Mission 002 `c458eb2`

## Goal

First independent engineering session on Host B without Codex, Cursor IDE, or mandatory cloud AI.

## SSD layout

Create with:

```text
.\.venv\Scripts\python.exe scripts\cursor\independent_engineer.py ssd-init --ssd-root X:\INDUS
```

Then copy/sync the application into `X:\INDUS\app` (this repo). Copy `deploy\ssd\launchers\*` into `X:\INDUS\launchers\`.

## Required before moving the SSD

See `deploy/artifacts/ARTIFACT_MANIFEST.json` and `docs/cursor/DEPLOYMENT_INVENTORY.md`.

Critical missing artifacts (not in git):

1. Portable CPython 3.12 → `toolchains/python/`
2. Wheelhouse → `toolchains/wheelhouse/` (+ venv under `app/.venv`)
3. Portable Git → `toolchains/git/`
4. llama.cpp CUDA + CPU servers → `toolchains/llama-cpp-*`
5. Coding + chat GGUF models → `models/`

Acquisition (no download until approved):

```text
.\.venv\Scripts\python.exe scripts\cursor\acquire_artifacts.py list
.\.venv\Scripts\python.exe scripts\cursor\acquire_artifacts.py download --ssd-root X:\INDUS --artifact-id ... --url ... --approve-download
.\.venv\Scripts\python.exe scripts\cursor\acquire_artifacts.py verify --ssd-root X:\INDUS
```

## Host B first live acceptance

See `docs/cursor/HOST_B_LIVE_ACCEPTANCE.md`.

## Owner approval

Trusted `CONTINUATION_PACKAGE.json` remains `approved: false`.  
Use `scripts/cursor/approve_continuation.py --i-authorize` to write a sidecar only.

## Safe shutdown / migrate

1. `launchers\indus-shutdown.cmd`
2. Encrypted backup of data home
3. On new PC: set `INDUS_SSD_ROOT`, run `indus-diagnose.cmd`, `migrate`
