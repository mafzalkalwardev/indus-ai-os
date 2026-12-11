# INDUS AI OS release candidate

The beta archive contains application source, Windows and Linux launchers, production dashboard assets and upstream notices. It requires a prepared Python 3.12 environment. The candidate is for development verification and owner review.

## Current development candidate

RC28 is the current unpublished development candidate, prepared from the latest Order 005 source. It includes the fixture-backed Qwen 2.5 ChatML, Llama 2 chat and Llama 3 Instruct prompt formats, managed model import and lifecycle safeguards, and T07 staged-input symlink/reparse path confinement. Two local Windows builds matched at SHA-256 `c38a99c1bcbbfeef678aa047b94c6cd30b810de81624fb1509ef21e3266ffa42`; the archive is `dist/order-005/rc28-debian-stage-confinement-a/indus-ai-os-0.1.0rc28-beta.zip`. Hosted verification is pending. Use the adjacent SHA-256 sidecar to verify the archive. Verification evidence and remaining gates are recorded in the Order 005 report and acceptance matrix. Do not treat this development candidate as a production release.

## Install and start

1. Compare the ZIP SHA-256 with the digest supplied through a trusted channel. Extract it into a new directory.
2. Create a project virtual environment with Python 3.12. On Windows, run `python -m venv .venv`, then `.venv/Scripts/python -m pip install -r requirements.txt -e .`. On Linux, use `python3.12 -m venv .venv` and `.venv/bin/python -m pip install -r requirements.txt -e .`.
3. Run `./launchers/windows/start.ps1` in PowerShell or `sh launchers/linux/start.sh` on Linux. Browse to `http://127.0.0.1:8765/`. Use Ctrl+C to stop the foreground runtime.
4. Keep private data in a protected runtime home. Configure approved model files and APIs locally when required. Back up and stop the runtime before changing executable versions or moving storage. See [runtime recovery](RECOVERY.md) and [offline maintenance](MAINTENANCE.md).

## Prepare an offline Python environment

On a connected machine with matching CPython 3.12 and the target platform, run `python launchers/offline_runtime.py prepare /path/to/new-wheelhouse` from the verified release. This downloads the pinned runtime and build wheels and prints the manifest SHA-256. Transfer the release and wheelhouse, and pass the digest through a trusted channel. On the offline machine, run `python launchers/offline_runtime.py install /path/to/wheelhouse --manifest-sha256 <trusted-digest> --venv .venv` from the final release directory. The installer verifies the platform, requirements and every wheel before creating the new environment. It uses local wheels with package indexes and build isolation disabled, then checks dependencies and imports the app. The standard launcher uses the resulting `.venv`. Prepare separate wheelhouses for Windows and Linux. Keep the extracted release at its installed path because the application is installed in editable mode. [pip download](https://pip.pypa.io/en/stable/cli/pip_download/) · [pip install](https://pip.pypa.io/en/stable/cli/pip_install/)

## Rebuild and verify from source

In the repository use Python 3.12, Node 24 and `npm ci`. Run `npm run typecheck` and `npm run build` in `frontend/`. Install the pinned developer Python requirements and run `python -m pytest`. Use `python scripts/package_release.py` to generate the archive and SHA-256 sidecar. Run `python scripts/verify_release.py <archive>` with the prepared environment to check package integrity, staged launch, dashboard serving, tool approval and history, shutdown and restore under a temporary home. Keep artifacts local until the owner approves publication.

An optional browser smoke uses installed Microsoft Edge or the configured Chromium executable. Native speech, tool browser and FFmpeg tests opt in using the environment flags documented in the repository's test matrix. Real model output, boot media, external business writes and hardware-dependent capabilities require their separate verification procedures.
