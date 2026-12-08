# INDUS AI OS release candidate

The beta archive contains application source, Windows and Linux launchers, production dashboard assets and upstream notices. It requires a prepared Python 3.12 environment. The candidate is for development verification and owner review.

## Install and start

1. Compare the ZIP SHA-256 with the digest supplied through a trusted channel. Extract it into a new directory.
2. Create a project virtual environment with Python 3.12. On Windows, run `python -m venv .venv`, then `.venv/Scripts/python -m pip install -r requirements.txt -e .`. On Linux, use `python3.12 -m venv .venv` and `.venv/bin/python -m pip install -r requirements.txt -e .`.
3. Run `./launchers/windows/start.ps1` in PowerShell or `sh launchers/linux/start.sh` on Linux. Browse to `http://127.0.0.1:8765/`. Use Ctrl+C to stop the foreground runtime.
4. Keep private data in a protected runtime home. Configure approved model files and APIs locally when required. Back up and stop the runtime before changing executable versions or moving storage. See [runtime recovery](RECOVERY.md) and [offline maintenance](MAINTENANCE.md).

## Rebuild and verify from source

In the repository use Python 3.12, Node 24 and `npm ci`. Run `npm run typecheck` and `npm run build` in `frontend/`. Install the pinned developer Python requirements and run `python -m pytest`. Use `python scripts/package_release.py` to generate the archive and SHA-256 sidecar. Run `python scripts/verify_release.py <archive>` with the prepared environment to check package integrity, staged launch, dashboard serving, tool approval and history, shutdown and restore under a temporary home. Keep artifacts local until the owner approves publication.

An optional browser smoke uses installed Microsoft Edge or the configured Chromium executable. Native speech, tool browser and FFmpeg tests opt in using the environment flags documented in the repository's test matrix. Real model output, boot media, external business writes and hardware-dependent capabilities require their separate verification procedures.
