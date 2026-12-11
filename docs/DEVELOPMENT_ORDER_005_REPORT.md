# Development Order 005

## T09 project-scoped application launch

- Added `desktop.launch_application`, gated by owner authentication, project capability grant, and an owner-configured application ID mapped to one absolute executable path. Approval previews show that path and the executor rechecks policy and the path after approval. Link/reparse paths and unsupported file types are rejected; launch uses `Popen` with `shell=False` and no caller-controlled arguments.
- `tests/test_tools.py` passed 8 tests with 1 expected skip. Tests prove no process starts on proposal, cross-project and unapproved IDs are denied, and a changed path is rejected after approval; process creation is mocked. No real application was launched.
- RC29 includes the launcher and dashboard form. Two local Windows packages matched at 14,952,302 bytes with SHA-256 `d012b0e71a41df80351f288fb8ddbcc7dfd03cd29992c3eca86bdeed2fc09eb1`. Archive inspection confirmed 212 entries, the launcher source and UI, the approved unchanged logo, and no GGUF weights. Exact staged verification passed on Windows AMD64: startup 1,563.31 ms; 20 health requests measured 15.42 ms median and 22.34 ms p95; assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals passed. The full local suite passed 154 tests with 14 skips; dashboard typecheck/build passed. Hosted verification of this refreshed archive is pending. Live app launch remains untested because process creation was mocked.

## RC28 development candidate

- Bumped the development beta version to `0.1.0rc28` so the candidate contains the latest verified source, including T07 staged-input symlink/reparse path confinement. `npm run typecheck` and `npm run build` passed; the full local Windows suite passed 149 tests with 14 platform/opt-in skips.
- Two final local Windows package builds matched at 14,937,046 bytes, SHA-256 `e98c14842214c787ff2b795d7ff8eefd830c2564c5f38251b5c89453ead3a380`. The 211-file manifest includes `os/debian/prepare_live.py` at digest `413e2f5e6f95793fc620d8bd8e21901392a67d2591ede3c5f01cc5d28e64a389`, preserves the approved logo and contains no model weights. Exact staged Windows AMD64 verification passed: startup 3,185.47 ms; 20 health requests measured 1.27 ms median and 16.46 ms p95; assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals passed.
- Hosted run [48813002559](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48813002559) passed Windows (151 tests, 12 skips), Ubuntu (146 tests, 17 skips), the live Linux FFmpeg/Tesseract suite (3 passed, 1 expected skip), dashboard, staged package verification, offline installation and cross-platform digest comparison. Hosted Windows/Linux package digests matched the local archive at `e98c14842214c787ff2b795d7ff8eefd830c2564c5f38251b5c89453ead3a380`. RC28 remains unpublished. Production readiness, Debian boot, live conversational inference and other open acceptance gates remain unresolved.
- After adding the Debian media packages to the live image list and documenting the change, two local Windows builds matched at 14,937,535 bytes, SHA-256 `fd8f71170bf95182f2f7f638b84aa06981dd7ad16da5d902e338db288a10b799`. Exact staged verification passed on Windows AMD64: startup 2,172.20 ms; 20 health requests measured 15.64 ms median and 18.87 ms p95; assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals passed. Hosted run [48820638763](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48820638763) passed all jobs and reproduced the same digest on Windows and Linux.
- After adding the T07 two-build comparator, two local Windows packages matched at 14,945,772 bytes, SHA-256 `bc78a9980688864b8986f93c64cea4b6101ddd11de0878c2675774141bcddd07`. The archive has 211 files, preserves the approved logo, includes the comparator, and contains no model weights. `tests/test_boot_preparation.py` passed 5 tests with 3 expected platform/privilege skips. Hosted run [48830930143](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48830930143) passed all jobs, including staged Windows verification and matching Windows/Linux package digests. No ISO build or boot is claimed.

## Debian 13 portable media CI

- Added a `portable-debian-media` CI job using a digest-pinned Python 3.12 Debian Trixie image and exact Debian FFmpeg (`7:7.1.6-0+deb13u1`), DejaVu (`2.37-8`) and Tesseract (`5.5.0-1+b1`) packages.
- Hosted run [48816061652](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48816061652) passed on commit `78b83be25995c1483b953fa669443745deca4ba0`: 3 real media tests passed, 1 Windows-only OCR test skipped as expected. The complete Windows and Ubuntu suites, existing Ubuntu media tests, dashboard, both package verifiers, offline installation and package digest comparison also passed.
- This confirms the media operations in Debian 13 userspace. It does not establish operation on the staged live image or prove ISO reproducibility, VM boot, device drivers, Secure Boot, or physical boot. T07 and the remaining T13 provider gates remain open.

## T13 live-image media dependencies

- Added `ffmpeg`, `fonts-dejavu-core` and `tesseract-ocr` to the Debian XFCE live image package list. The Windows boot-preparation suite passed 3 tests with 3 expected Linux/privilege skips; the staging test now asserts all three package names are included. Existing Debian 13 hosted media tests exercise the same tools and pass 3 cases with 1 expected Windows-only skip.
- No image was built, so package installation in the live image, image reproducibility, and boot remain unverified. Do not treat staged configuration as image acceptance.

## T07 two-build reproducibility comparison

- Added `os/debian/build_live.py --compare FIRST_BUILD SECOND_BUILD`. Each build now records a unique invocation ID; comparison rejects the same directory or build ID, verifies build-input records and both BIOS/UEFI El Torito entries, rehashes the ISO/package manifest/boot report, and requires exact equality of plan, build tool versions, staged-input hashes and output hashes.
- The focused Windows suite passed 5 tests with 3 expected Linux/privilege skips. Fixtures cover matching builds, changed tools or ISO output, repeated IDs/directories, tampered output evidence and successful CLI reporting. The snapshot-plan command still emits the same deterministic plan.
- Hosted run [48830930143](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48830930143) passed Windows and Ubuntu tests, Debian media, dashboard, staged Windows package verification and Windows/Linux package digest comparison. Both hosted hashes equal the local archive hash above. Staged Windows verification passed assets, shutdown, restore, tool history, encrypted recovery, project access/discovery and approvals; startup was 2,118.94 ms and 20 health requests measured 0.85 ms median and 1.11 ms p95.
- No ISO build or VM boot was performed. This makes the future two-build comparison auditable but does not establish actual reproducibility or boot acceptance.

## T12 read-only GitHub issue listing

- Added the `projects.list_issues` operation for the configured GitHub repository. It requires an approved account/project and one-use approval, works with external publishing disabled, sends a bounded GET request, omits pull requests and sanitizes issue fields. Fixture tests cover project scoping, read-only HTTP semantics, field minimization and cross-repository URL rejection.
- The focused integration suite passed 6 tests. A live TestClient/API-path validation used the existing GitHub CLI credential through a temporary environment variable and a disposable app home. It read 4 open issues from `mafzalkalwardev/indus-ai-os`; only the count and repository were emitted. No remote issue was created or modified. Other provider account checks and GitHub write validation remain pending.
- The full local suite passed 151 tests with 14 skips. Two local Windows RC28 builds matched at 14,940,462 bytes and SHA-256 `b2ea14c1fc62624927a118ee728b67744a33b11b09f597078011fb1eaf2ed323`. Local exact staged verification timed out while waiting for the approvals tool-execution response, with host free RAM under 1 GiB. Hosted run [48824662460](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48824662460) passed all jobs; Windows staged verification passed on the matching archive digest (startup 1,526.44 ms; health median 1.46 ms, p95 1.88 ms; assets, shutdown, recovery, project access/discovery and approvals passed), and the Windows/Linux package digest comparison matched the local archive. RC28 remains unpublished; production and remaining Order 005 gates stay open.

## Linux FFmpeg and Tesseract CI coverage

- The hosted test matrix now pins Linux to the `ubuntu-26.04` runner observed in run 48596470411. Its Linux test job installs exact Ubuntu package versions for FFmpeg (`7:8.0.1-3ubuntu2`), DejaVu fonts (`2.37-8build1`) and Tesseract (`5.5.0-1build1`), then requires the opt-in live FFmpeg transforms and Linux Tesseract API check instead of silently skipping them when FFmpeg is absent.
- The API OCR regression checks Linux capability and recognized output using a PNG rendered by FFmpeg with the pinned DejaVu Sans font. The first hand-drawn bitmap produced `LHOUS` under Tesseract; after replacing it, hosted run [48600809910](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48600809910) passed all jobs for `abd54aa0f9732839c19fcd040dcfda85f5425687`. Linux media tests passed 3 cases, including OCR, with one expected Windows OCR skip; Ubuntu passed 145 tests with 17 platform/opt-in skips. Windows passed 151 tests with 11 skips; dashboard/package/offline-install checks passed; Windows/Linux package digests matched at `bfff5e683d38f90049431d4a6f12857c851518f9a4bba247c6a97348d4189e6a`. Local Windows FFmpeg tests passed 2 cases and the full suite passed 149 tests with 13 skips.
- This is hosted Ubuntu toolchain evidence, not Linux FFmpeg/Tesseract acceptance on the portable Debian image. Vision and generation providers remain unverified.

## Debian staging path confinement

- Review found that the staging verifier rejected symlinked leaf files but could follow a symlinked parent directory while hashing a prepared input. `prepare_live.checksums` now validates the root and each path component, rejects symlinks and reparse points, verifies intermediate directories and regular-file leaves, and confirms resolved containment before comparing the checkout digest.
- Added a Linux-only regression that replaces the staged `config/` directory with a symlink to a temporary outside tree and expects verification to reject it. Windows `tests/test_boot_preparation.py` passed 3 tests with 3 platform/privilege skips; Python compilation and `git diff --check` passed. Hosted run [48808945235](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48808945235) passed all Windows/Ubuntu, dashboard, package and digest jobs, including the Linux symlink regression; cross-platform package digests matched at `758005b3bff621cc642a1d36f9e00102e312ae78392e4141d2feb0639907e7f1`.
- No ISO was built and no disk or VM changes were made. Authorized ISO reproducibility and BIOS/UEFI/Secure Boot boot acceptance remain open.

## Phase 0: draft branch reconciliation

- GitHub reports all three development pull requests open and draft: PR #16 targets `main` from `codex/portable-foundation` at `710f4d3626f1201fd34ea308b777ab47c09b3f0d`; PR #17 targets that branch from `codex/order-004-inference` at `f0576b264b67d6814ebbd406c712e4776c1e5054`; PR #19 targets the Order 004 branch from `codex/order-005-intelligence`.
- The base/head object IDs match across each stack boundary: PR #17's base equals PR #16's head, and PR #19's base equals PR #17's head. The Order 005 branch remains a continuation from the synchronized Order 004 checkpoint; earlier branches and `main` were left unchanged. At this reconciliation, PR #19's remote head was `ef8a1cc1acd22ffd06e8946949118362c07bbbbe` and matched the local branch.
- These PRs remain drafts. No merge or release was performed.

## Phase 1: managed inference memory accounting review

- Source inspection confirmed that `ManagedEngine.prepare` checks the full estimate before launch, `ManagedEngine.launch` checks the same full estimate again after the process starts, and `ManagedEngine.manager` repeats that check while the backend remains active. Windows available RAM comes from `GlobalMemoryStatusEx`; after launch it already reflects memory currently in use by the backend. This can count some model memory twice and can reject a loaded backend when constructing the active inference manager.
- Existing `tests/test_managed_inference.py` passed 10 tests. Its post-start rejection fixture verifies that the guardian closes a backend when admission fails. It does not establish how much of the model estimate is safely creditable after startup.
- No accounting change was made. The last live Stories260K measurement showed a 49,152,000-byte reduction in available RAM against a 19,742,720-byte process working set. Those values differ, and neither measures mapped pages, KV growth, or the peak needed during generation. The current host has no inference budget and no Qwen GGUF, so a live conversational-model measurement is unavailable. The 2 GiB reserve and conservative post-start rejection remain intact pending phase-by-phase measurements on a host that fits the target model.
- Documentation checkpoint `7504a9934c654773ffbb18fb50515c4365cfc979` passed hosted run [48595118625](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48595118625), including Windows/Ubuntu tests, dashboard checks, package verification, offline installation and package digest comparison.
- Its evidence-record commit `3fac8bb80996f99a6a599858c365ac0b6935854c` passed hosted run [48595684458](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48595684458) with the same cross-platform test, dashboard, package, offline-install and digest checks.

## Windows AppContainer known-project verification

- Added `scripts/verify_appcontainer_workspace.py`, a repeatable Windows-only harness that creates a uniquely named disposable AppContainer profile, copies a minimal Python 3.12 runtime into that profile's private storage, and executes a fixed calculator project with a known acceptance assertion.
- `python -m py_compile scripts/verify_appcontainer_workspace.py` passed. `python scripts/verify_appcontainer_workspace.py` passed on this Windows host: `{"passed": true}`. The child ran without network capabilities, verified its AppContainer token and repository README denial, with an explicit minimal environment, one active process, a 160 MiB process-memory limit, a three-second process CPU limit, and a configurable 1–20 second wall-clock timeout. The harness removes the exact temporary workspace and profile after the run. The full local Windows suite passed 149 tests with 12 skips and one existing deprecation warning. Commit `b17ea9202b32bd07d6b352b66e71c440230771f4` passed hosted run [48504484294](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48504484294). Evidence-record commit `cdcf36a03465d30944b58d6cca7cda534c3fd979` passed hosted run [48505018840](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48505018840), including Windows/Ubuntu tests, dashboard checks, package verification, offline installation and package digest comparison.
- This closes only the fixed known-project execution check. It is not model-generated/autonomous coding acceptance. Hard storage quotas remain unverified because the host denied the read-only `fsutil quota query C:` probe; generated patch application and allowlisted project build/test commands remain disabled pending a storage-containment design and further validation.

## RC27 multi-template development candidate

- Updated the development beta version to `0.1.0rc27` so the candidate contains Qwen 2.5, Llama 2 and Llama 3 prompt-format support and owner model-registration choices.
- The final local Windows archive, including the RC27 changelog and release path, is 14,932,816 bytes with SHA-256 `cbec77990728297a0c70c41ef4a5696bcf3862adbb1afee30fb215d20daa7d64`; two builds matched. Exact-archive `scripts/verify_release.py` passed on Windows AMD64: startup 1,580.61 ms; 20 health requests measured 16.11 ms median and 23.72 ms p95; assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals passed.
- Full local suite passed 149 tests with 12 skips and one existing Starlette/httpx deprecation warning. Focused inference/managed-inference/model-import suites passed 46 tests. Dashboard typecheck/build passed. Commit `598cf1e874c8ae7ac92700057de29917362dd22b` passed hosted run [48468413529](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48468413529): Windows/Ubuntu tests, dashboard, Windows/Linux package verification, offline install and cross-platform digest comparison. Candidate remains unpublished and contains no model weights.

## Pinned Debian binary package inputs

- The live-build plan previously pinned bootstrap and chroot packages to Debian snapshots but used moving current mirrors for binary packages, so same-snapshot rebuilds could resolve different ISO contents. The plan now points both binary mirrors at the selected Debian and Debian Security snapshots, retaining apt signature verification and the existing `SOURCE_DATE_EPOCH`.
- `tests/test_boot_preparation.py` now asserts all four package-resolution mirrors share the chosen timestamp. This proves configuration consistency only; no ISO was built, and reproducibility still requires two builds on the authorized isolated Debian host.
- Commit `db199427d58b62aef5ac6f140d2987f791821537` passed hosted run [48465675854](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48465675854): Windows and Ubuntu tests, dashboard checks, Windows/Linux package verification, offline runtime installation and cross-platform package digest comparison.

## RC26 development candidate

- Bumped the unpublished beta version to `0.1.0rc26`. It contains the latest verified managed model import, including upload serialization, resource guards, storage path classification and partial-file cleanup on cancellation or client disconnect.
- Two Windows builds matched at 14,927,322 bytes, SHA-256 `c5529c0f65e10927742cce64faf43bf90b598c48cc9ee56f60c9c616cc34f521`, at `dist/order-005/rc26-interrupted-model-import-cleanup/indus-ai-os-0.1.0rc26-beta.zip`. The candidate contains no model weights and remains local/unpublished.
- Exact archive verification passed on Windows AMD64: startup 1,571.75 ms; 20 health requests measured 16.32 ms median and 17.06 ms p95; dashboard assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals passed.
- Windows offline install from the exact archive passed: extracted into `dist/order-005/rc26-interrupted-model-import-cleanup/windows-offline-stage`, prepared 21 pinned wheels with `launchers/offline_runtime.py prepare`, and installed into a local venv using the recorded manifest digest `507495480527a911f15fe80e222ffe7085cd6861e1e68308cf684d2a5b597203`. The install used `--no-index`, passed `pip check`, and imported `indus.main` from the staged package. No global software was installed.
- Full Windows suite passed 145 tests with 12 skips and one existing Starlette/httpx deprecation warning, including the added live-junction test. Dashboard `npm ci`, typecheck and production build passed. Source code commit `7029adae21b14536494d995f55cdb447b84cdbc0` passed hosted run [48459785981](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48459785981). Versioned RC26 commit `0bab738979e513ebed2f98d02695662d20bf248b` passed hosted run [48461155779](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48461155779): Windows/Ubuntu tests, dashboard checks, both package verifiers, offline installation and exact package digest equality. Both hosted digests equal `c5529c0f65e10927742cce64faf43bf90b598c48cc9ee56f60c9c616cc34f521`. Hosted verification of the added junction test is pending.

## Import concurrency checkpoint

- Stream interruption cleanup: the GGUF import endpoint removes temporary artifacts on `asyncio.CancelledError` and Starlette `ClientDisconnect`; disconnects become HTTP 400. ASGI cancellation and client-disconnect fixtures verify no artifact or manifest remains. Focused `tests/test_model_import.py` passed 13 tests; full Windows suite passed 144 tests with 12 skips and one existing Starlette/httpx deprecation warning. Commit `7029adae21b14536494d995f55cdb447b84cdbc0` passed hosted run [48459785981](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48459785981) on Windows/Ubuntu, dashboard checks, Windows/Linux package verification, offline installation, and package digest equality.
- Added six path-confinement API fixtures that simulate symlink and junction classifications for `models/`, `config/`, and `config/models.json`; all return HTTP 409 before publishing data. Added a Windows integration test that creates an actual outside-home directory junction with `cmd.exe /d /c mklink /J`; the endpoint rejects it with HTTP 409 and writes no data. Native symbolic-link creation was denied with WinError 1314, so actual symlink behavior remains unverified; no privilege or setting changes were made. Focused `tests/test_model_import.py` passed 14 tests; full local Windows suite passed 145 tests with 12 skips. Hosted run [48463632457](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48463632457) passed Windows/Ubuntu tests, dashboard checks, package verification and digest equality; hosted Windows suite passed 147 tests with 10 skips, including the live junction regression.
- Added resource-exhaustion regressions for local GGUF import. Initial free space below the reserve-plus-header threshold returns HTTP 507 before import; simulated mid-stream space loss also returns HTTP 507 and removes the temporary upload without publishing a manifest. Focused `tests/test_model_import.py` passed 5 tests; full Windows suite passed 136 tests with 12 skips and one existing Starlette/httpx deprecation warning. These are deterministic API fixtures; they do not consume real project disk space. Commit `7b0186e0e0551be3bfc6f1fe023dc70f12cba2b8` is pushed to the private development branch. Hosted run [48457508048](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48457508048) passed Windows/Ubuntu tests, dashboard checks, Windows/Linux package verification, offline installation and package digest equality.
- Added a per-runtime lock around local GGUF registration. If an import is in progress, another request receives HTTP 409 before creating a temporary artifact. This prevents concurrent requests from racing on model IDs, artifact replacement, and manifest publication.
- Verification: `.venv/Scripts/python.exe -m pytest tests/test_model_import.py -q --tb=short` passed 3 tests, including the busy-slot rejection and no-write check. Full `.venv/Scripts/python.exe -m pytest -q --tb=short` passed 134 tests with 12 skips and one existing Starlette deprecation warning. `git diff --check` passed.
- RC25: two local Windows packages matched at 14,925,763 bytes, SHA-256 `2026de3b4fc2faaa4017ec2e2ba486154d30be636b877d050793295e00159028`. Exact staged verification passed on Windows AMD64 (startup 1,551.94 ms; health median 15.99 ms, p95 16.73 ms across 20 requests; assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals). Candidate: `dist/order-005/rc25-model-import-serialization/indus-ai-os-0.1.0rc25-beta.zip`.
- Hosted run [48456172138](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48456172138) passed Windows/Ubuntu tests, dashboard checks, Windows/Linux package verification, offline runtime installation and package digest comparison for commit `b1eba052d1a6b9287712d7577b26b8ba204d7498`. Live model compatibility remains open. RC25 is unpublished; production acceptance is not claimed.

## Dashboard model-import checkpoint

- Added a Models-page local GGUF import flow backed by owner-authenticated `POST /api/models/import`. The browser streams the selected file; the backend enforces a 16 GiB ceiling and retains at least 10 GiB free, rejects symlink/junction storage roots and duplicate IDs, validates GGUF structure, computes SHA-256, checks model resource metadata, and records the supplied license and provenance before adding it to the manifest. The artifact is stored under the portable `models/` directory. No weights were downloaded or imported during verification.
- Verification: `.venv/Scripts/python.exe -m pytest tests/test_model_import.py tests/test_managed_inference.py tests/test_gguf.py -q --tb=short` passed 15 tests; `.venv/Scripts/python.exe -m pytest -q --tb=short` passed 133 tests with 12 skips and one existing Starlette deprecation warning; `npm run typecheck` and `npm run build` passed in `frontend/`; `git diff --check` passed. Tests confirm owner protection, valid artifact registration and digest, and rejection/cleanup of malformed GGUF input.
- Final RC24 Windows package builds matched at 14,925,180 bytes with SHA-256 `18ea0c51b12df60d91ec4e5616bb8d8dbc02196f724820ae759110ed01dd4669`. Exact staged verification passed on Windows AMD64: startup 1,570.27 ms; median health 16.22 ms and p95 16.98 ms over 20 requests; dashboard assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals passed. Candidate path: `dist/order-005/rc24-dashboard-model-import-release/indus-ai-os-0.1.0rc24-beta.zip`.
- Hosted run [48454795720](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48454795720) passed Windows/Ubuntu tests, dashboard checks, Windows/Linux package verification, offline runtime installation and package digest comparison for final commit `3123c8a200d06ac0daf3fb12c4d6eb8cf3d67a5c`. Earlier run 48454231149 also passed on the preceding source commit. Live OS-model compatibility remains open. RC24 is unpublished; production readiness is not claimed.

## Continuation verification, December 10, 2026

- Managed inference artifact confinement: ManagedEngine.prepare now resolves registered GGUF paths and rejects artifacts outside the approved runtime-data and home/models roots. Outside-root rejection and approved home/models acceptance regressions passed; focused tests/test_managed_inference.py passed 10 tests. Full .venv/Scripts/python.exe -m pytest -q --tb=short passed 131 tests with 12 skips and one existing Starlette deprecation warning. Two local RC23 archives matched at 14,916,873 bytes, SHA-256 fe6badf3df7a047d67e7faca70dbb8cce6fdf9fc2329e1b0a71b7e6ba66dffcb. Exact staged Windows AMD64 verification passed (startup 1,560.88 ms; 16.24 ms median, 16.92 ms p95 across 20 health requests; assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals). Hosted run [48450821404](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48450821404) reproduced matching Windows/Linux package digests and passed Windows/Ubuntu tests, dashboard checks, staged package verification and offline runtime installation. This closes manifest path revalidation for managed startup; broader isolation and hard storage quotas remain open.
- T08 cancellation evidence: added a regression for the existing disconnect-aware request wrapper. A disconnected request returns HTTP 499 and cancels the pending provider coroutine before it can return or be recorded. `INDUS_TEST_NATIVE_SPEECH=1 .venv/Scripts/python.exe -m pytest -q --tb=short tests/test_voice.py` passed 6 tests, including the installed Windows en-US speech round-trip. Full `.venv/Scripts/python.exe -m pytest -q --tb=short` passed 130 tests with 11 skips and one existing Starlette deprecation warning; dashboard typecheck/build passed. RC22 local repeat packages matched at 14,916,422 bytes, SHA-256 `a1082e5f452dd3c33bd6e9a1141244073740703b8aab0a2d361f8394edf5af46`. Exact staged Windows AMD64 verification passed (startup 1,566.59 ms; 16.22 ms median and 17.00 ms p95 over 20 health requests; assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals). Hosted run [48449072273](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48449072273) reproduced matching Windows/Linux package digests and passed Windows/Ubuntu tests, dashboard checks, staged package verification and offline runtime installation. Physical microphone and additional-locale acceptance remain open.
- Prior RC21 development candidate, superseded by RC22 at `dist/order-005/rc21-shared-dashboard/indus-ai-os-0.1.0rc21-beta.zip` (14,916,406 bytes; SHA-256 `0ece0429cedb12b82ea7a8df367eb822a91399277e6a18efc03684ea51dccf86`). Two local Windows packages matched; the shared dashboard artifact from run 48444753368 exactly matched local `frontend/dist`. The exact archive passed the staged verifier on Windows AMD64: 1,579.94 ms startup, 16.20 ms median and 17.20 ms p95 over 20 health requests, assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals. Hosted run 48444753368's Windows and Linux package digests both equal the local SHA; Windows/Ubuntu tests, dashboard checks, verifiers and offline runtime installation passed. RC21 remains unpublished; production acceptance is open.
- To remove platform-specific dashboard bundling from package comparison, CI now builds `frontend/dist` once in the Ubuntu dashboard job, uploads it with pinned `actions/upload-artifact` v7.0.2, and downloads the exact artifact in the Windows package job with pinned `actions/download-artifact` v8.0.2; Windows retains `npm run typecheck`. Hosted run [48443050162](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48443050162) passed Windows/Ubuntu tests, dashboard checks, both package verifiers, offline runtime installation and package digest comparison. This mitigates independent frontend build drift; the cause of earlier run 48441200337's mismatch remains unconfirmed.
- T15 reproducibility signal: hosted run 48441200337 passed Windows/Ubuntu tests, dashboard checks and Windows/Linux package verifiers, but `compare-package-digests` failed because the two frontend manifests contained different generated JavaScript bundle names and `frontend/dist/index.html`. Subsequent runs 48441266666 and 48442234218 passed the comparison with no frontend source changes. The cause is unconfirmed; do not treat the later passes as proof that the intermittent mismatch is fixed.
- T08 native Windows capability probe reported only `en-US` for synthesis and recognition. With `INDUS_TEST_NATIVE_SPEECH=1`, `.venv/Scripts/python.exe -m pytest -q --tb=short tests/test_voice.py` passed 5 tests, including an in-memory native "Hello world" synthesis/transcription round-trip. API fixtures now verify both STT and TTS explicitly report unsupported `ur-PK` with HTTP 422 and the unavailable-language detail. No microphone or external audio service was used; physical microphone quality and additional locale acceptance remain open.
- Provider-boundary hardening commit `7aa86bd797e954ae68d7199bf08f0a1bca57c8f6` rejects control and bidirectional formatting characters in direct `desktop.set_text` calls before the PowerShell worker launches. Its regression test confirms invalid values do not invoke the subprocess. Hosted run [48440004487](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48440004487) passed Windows and Ubuntu tests, dashboard typecheck/build, Windows/Linux package verification, offline runtime installation and cross-platform package digest comparison.
- T09 native text entry now has a registered `desktop.set_text` action. It requires owner sign-in, project capability and an exact allowlisted window title; at execution it resolves exactly one visible, enabled, non-password Edit control by accessible name, checks the control is in that window, writes through UIA ValuePattern and verifies the value. Text is bounded to 16 KiB, control/bidi formatting is rejected in both broker and provider, the owner preview displays the exact string, and audit history does not include it. Broker and subprocess-wrapper fixtures cover authorization, preview, bounds, replay, timeout, output identity, platform denial and audit redaction. The embedded PowerShell passed a parse-only PowerShell AST check. The final local suite passed 128 tests with 12 skips and one existing Starlette deprecation warning. Dashboard typecheck and build passed. Live native field interaction remains unverified: the local command policy rejected launching the disposable UIA target before it ran.
- Hosted run 48437740893 first exposed a cross-platform setup error in the broker API fixture: `desktop.set_text` is correctly filtered on non-Windows hosts. The fixture now isolates platform filtering while the provider still denies non-Windows execution. Commit `aff1dac1457cccc7c88d1d53aea1582922964f14` passed run 48438198363 across Windows/Ubuntu tests, dashboard checks, Windows/Linux package verification, offline runtime installation and digest comparison.
- Latest `.venv/Scripts/indus.exe hardware` probe measured 1,915,031,552 bytes available RAM, zero inference budget and 33,208,152,064 bytes free on D:. Qwen's configured GGUF is still absent. A read-only `Test-Path` reconfirmed the registered Ubuntu `ext4.vhdx` is missing; no WSL repair was attempted.
- Rechecked the Windows host with `.venv/Scripts/indus.exe hardware`: 2,339,561,472 bytes available RAM, 192,077,824 bytes inference budget after the unchanged reserve, and 33,276,284,928 bytes free on D:. Qwen's measured requirement is 764,029,792 bytes, so no model download or startup was attempted.
- Repeated the opt-in native text-entry experiment with a disposable WinForms target. The UI Automation tree did not expose a uniquely named editable control, and the end-to-end action failed. The prototype was discarded; the existing approved button capability is unchanged. `INDUS_TEST_DESKTOP_UIA=1 .venv/Scripts/python.exe -m pytest -q --tb=short tests/test_desktop_interaction.py` ended with 1 failed and 1 passed because text entry could not resolve its editable fixture. Without the opt-in UIA variable, `.venv/Scripts/python.exe -m pytest -q tests/test_desktop_interaction.py tests/test_tools.py` passed 7 tests with 2 skips.
- RC20 packaging normalizes web and Debian package-list line endings, uses stored ZIP entries independent of zlib, and compares Windows/Linux per-file manifests and archive digests in CI. Two local builds matched at 14,903,281 bytes and SHA-256 `9f269d076564b27073a536f92c3f9ececcdf2471ec47a7ffe56a5151911e09ae`; hosted run 48410865073 passed Windows, Ubuntu, dashboard, both staged package verifiers, offline runtime installation and cross-platform digest equality. A fresh staged Windows verification of this exact archive passed assets, shutdown, plaintext backup restore, encrypted recovery, tool history, project access/discovery and approvals. Startup measured 1,570.78 ms; twenty health requests measured 16.12 ms median and 18.29 ms p95. RC20 remains unpublished.
- Reconciled the current release rows to RC20. Remaining independent gates include isolated Debian ISO/boot acceptance on an authorized host, additional voice locales/devices, live business-account validation, general generated-code isolation, and production acceptance.
- Fresh Qwen preflight recheck measured 1,828,962,304 bytes available RAM and zero inference budget after the unchanged reserve, below the 764,029,792-byte requirement. The configured Qwen GGUF is absent; the pinned runtime archive is present. The owner-operated verification script performs its budget check before artifact staging. No Qwen run or weight download was attempted.
- T07 host recheck: `wsl.exe --list --quiet` lists Ubuntu, but launch fails before Linux starts because its registered `ext4.vhdx` file is missing (`Wsl/Service/CreateInstance/MountDisk/ERROR_PATH_NOT_FOUND`). No WSL repair, install or system change was attempted; authorized ISO build and boot acceptance remain pending.
- Temporary Windows AppContainer probes, removed after execution, verified profile create/delete and child tokens. A sanitized environment child was denied repository README access and loopback networking; a copied Python 3.12 standard runtime ran under `-I -S`. A second probe inherited only an explicit log-handle allowlist; an inheritable parent README handle was absent. A one-process job blocked child creation, a 160 MiB process-memory cap rejected a 256 MiB allocation, a three-second process CPU-time cap terminated an infinite loop (exit `3221225540`), and job-handle closure terminated a second child. Both disposable profiles were deleted. No generated project code or known-project acceptance test ran. Hard profile-storage quotas remain open; read-only `fsutil quota query C:` returned `Error 5: Access is denied`, and no volume quota setting was changed. This is feasibility evidence only. The tool policy rejected changing ACLs on a host-only sentinel; the repository README provided a read-only negative-access fixture.
- Documentation checkpoint `4d6b2c1` passed hosted run 48425662579: Windows and Ubuntu tests, dashboard checks, Windows/Linux staged-package verification and package digest comparison all succeeded.
- Model planning and replanning can opt in separately to saved memory; both API defaults are `use_context=false`, and the dashboard exposes distinct checkboxes. Initial planning retrieves relevant project notes; replanning retrieves relevant project and matching-goal notes while excluding other goals. Context is capped at 2 KiB and labeled as untrusted reference data; strict capability and plan validation remains unchanged. The focused goal/context tests passed 10 tests, and `.venv/Scripts/python.exe -m pytest -q` passed 123 tests with 12 skips and one existing Starlette deprecation warning. `npm run typecheck` and `npm run build` passed. Fixtures covered both default-off paths, project and goal retrieval, cross-goal exclusion, action-shaped text, rejection of an unauthorized capability and acceptance of a later valid fixture plan. Live-model behavior remains unverified.

## Reconciliation and managed inference

- Created `codex/order-005-intelligence` from synchronized `f0576b2`. Draft PR #16 targets main, and draft PR #17 targets PR #16's head branch. The owner's diagnostic file was preserved and ignored.
- Windows measured 1,627,402,240 bytes available RAM, zero inference budget and 33,508,343,808 bytes free on the project volume. Qwen was not downloaded.
- December 11, 2026 owner-run Qwen preflight: `.venv/Scripts/python.exe scripts/verify_live_inference.py --qwen` measured 645,062,656 bytes available RAM, zero inference budget after the unchanged 2 GiB reserve, versus 764,029,792 bytes required. The pinned runtime ZIP (25,641,752 bytes) and Stories260K GGUF (1,185,376 bytes) were already present; the Qwen GGUF was absent. The script exited at the budget guard before artifact staging, so no download or inference occurred.
- Managed inference adds owner-only start and stop, pinned executable and model hashes, dynamic loopback binding, ephemeral authentication, identity verification, dashboard status polling and an owned-child pipe guardian. Register a conversational model, initialize owner access, and add an ignored `config/model-runtime.json` containing `executable`, `sha256` and optionally `threads`. The executable must be under the configured runtime storage. The supported flags match the Order 004 llama.cpp CPU build.
- The pre- and post-start checks retain the full estimate above the 2 GiB reserve. The post-start check can conservatively count already-resident memory in the estimate. The Order 004 working-set sample is insufficient evidence to credit it back, since resident pages and future peak allocations differ. No credit was introduced.
- Targeted inference, chat and planner tests passed (27), along with the frontend type check and build. Managed startup was fixture-tested. The guardian exercised a real disposable process. Live managed Qwen, general runtime compatibility and resumable transfers remain pending.
- Next independent task is persistent owner goal state and restart recovery.

## Persistent goals

- Added SQLite goal specifications, priority, bounded dependency lists, resource deadlines, revision-checked owner controls, checkpoints and execution history. Available capabilities collect read-only hardware and conversation inventory. Existing tasks and goal steps share one sequential worker.
- Plans require explicit owner approval. After evidence collection, owner verification records acceptance or failure against the stored criteria. In-flight evidence is discarded after pause or cancel. Recovery resumes interrupted eligible work within its attempt budget.
- New Goals dashboard supports manual creation, plan review and state transitions. The API supports multi-step DAGs. Targeted goal, task and lifecycle tests passed (11). Type check and frontend build passed.
- Next is model-driven proposal of the same strictly validated, read-only graph.

## Model planning and development beta

- A conversational local model can propose bounded DAG steps. The result is parsed under an exact schema and revalidated against owner capabilities and dependencies before a pending approval is written. Malformed, cyclic and unauthorized results create no goal. Live Qwen planning remains RAM-gated. Automatic replanning and broader agent roles remain open.
- Authenticated Edge smoke created and approved a goal, collected a real host report and confirmed its criteria. Full Windows Python regression passed 71 tests with 5 optional/platform skips. Dependency consistency, frontend type check and build passed.
- RC4 is a development candidate. The next independent milestone is the extensible role registry and bounded delegation over the existing goal queue, followed by the other gates in the intelligence roadmap.
- Two local RC4 builds matched at SHA-256 `0470a1cc535f8e70783fcbdaddd65f3253f46b6de192a704b9057730d933875a` (347,376 bytes). Windows staged startup, dashboard assets, shutdown, and backup restoration passed using `scripts/verify_release.py`. The archive remains local under `dist/order-005/verified`.

## Logical roles and delegation

- Registered all 12 logical roles with instructions, tool allowlists, model preferences, evidence types and per-step limits. Each new goal persists the chosen role per step. Older goals resolve a default role when executed. Step results are handed only to consumers that explicitly name them as dependencies. Structural review is separate from the owner's final acceptance.
- The Agents dashboard shows the authenticated registry, and Goals displays assigned roles. All roles use the current four read-only capabilities. Standalone coding, media, external-account and general agent tools are outside this registry.
- Eleven targeted goal, workflow and planner tests passed, including forbidden delegation and dependency-only hand-off. Type checking and the frontend build passed. This evidence verifies deterministic dispatch and review. Live role planning is still RAM-gated.

## Developer workspace

- Added owner-only SQLite text snapshots, a developer dashboard, scoped inspection and search, model or manual patch proposals, previews, one-time revision-bound approval and rollback. Create and edit paths must be explicitly allowlisted. Snapshots and proposals have file, byte and revision limits.
- The syntax check compiles without executing submitted code. In a controlled disposable calculator test, fixture model output proposed a repair. The unchanged original failed the trusted acceptance script, the approved revision passed, reuse was rejected, and restoring revision zero recovered the original. Live developer proposals and a general isolated build/test runner are pending.
- Seven targeted developer and goal tests passed. Type check and frontend build passed.

## Curated context and RC5

- Owner-authenticated context supports working, project, goal and preference notes. Source conversations and goal IDs are validated in the same project. Offline relevance ranking is bounded to 256 records per project and 2 KiB of retrieved context per opted-in chat turn. Exact duplicates are deduplicated. Expired notes are excluded immediately and can be purged. Conversation summaries use bounded extractive previews and are not automatically saved.
- The original user message stays intact in SQLite. Context is marked as untrusted in the local prompt, and common credential patterns are rejected in curated notes. The optional knowledge embedding interface remains separate. Live model retrieval quality is unverified.
- Final Windows baseline passed 76 tests with 5 platform/capability skips. The authenticated Edge smoke used actual goal execution, developer patch approval and syntax checking, and context note storage. Type check, build and `pip check` passed. The hardware recheck measured 1,911,590,912 bytes available and zero inference budget.
- Roles checkpoint `51f1e82` and developer checkpoint `36614ed` passed hosted CI (48069943181 and 48070553227). Next independent scope is modular computer/tool providers and security hardening. Qwen, a general sandboxed coding runner and production acceptance remain open.
- Two local builds of `dist/order-005/verified/indus-ai-os-0.1.0rc5-beta.zip` matched at SHA-256 `e40fb5e07357304f3c4ff95a3c05bec10e2959bbdc8aa5bea28acaa4a255773a` (359,474 bytes). Windows packaged startup, bundled assets, shutdown and SQLite backup restoration passed. The archive and checksum remain local.
- RC5 hosted run 48071344692 passed Windows, Ubuntu and dashboard jobs and reproduced the local ZIP digest on Ubuntu.

## Registered computer tools

- Extracted tool implementations from the approval broker into a registered provider catalog. Existing actions retained their policy names. Each proposal now validates applicable fields and returns a server-generated preview before allocating a one-use token. Invalid paths are rejected before approval. Workspace symlink, reparse-point and linked-file checks remain at execution.
- Added scoped document extraction and a killable hardware probe. The Terminal screen shows the preview before executing. The audit excludes request details and file contents. Browser actions still require the optional browser worker and pinned Playwright source-checkout dependencies.
- With `INDUS_TEST_TOOL_BROWSER=1`, `.venv/Scripts/python -m pytest -q tests/test_tools.py tests/test_media.py` passed 5 tests with 2 optional media skips. A local Edge fixture exercised browsing and viewport captures. A real local hardware probe and disposable DOCX passed. Native launch used a fixture adapter; general desktop and clipboard remain open. `npm run typecheck` and `npm run build` passed.
- Windows reported 2,043,981,824 bytes of available RAM and 33,506,476,032 bytes free on the project volume. The 2 GiB reserve left zero inference budget. Next independent milestone is owner session and vault hardening.
- Checkpoint `72ddcfc` passed hosted Windows, Ubuntu and dashboard run 48072422253. Full local Windows suite passed 78 tests with 4 skips, with the real Edge browser tool test enabled.

## Owner session and vault lifecycle

- Tool approvals created under owner authentication are bound to the original session. A replacement session cannot reuse them. The Dashboard discard action now revokes the token at the broker. Unsafe requests with cross-origin browser metadata are denied, and delayed unauthorized responses cannot erase a newer dashboard login.
- An authenticated owner can lock the configured encrypted vault from Security. Locking drops its in-process mapping and prevents credential use even if an environment variable is available for the same account. Dispatch rechecks lock state after its durable claim. If locking won the race, the approved operation remains available for later owner review.
- `.venv/Scripts/python -m pytest -q tests/test_owner_access.py tests/test_integrations.py tests/test_tools.py` passed 10 tests with 1 optional browser skip. An encrypted disposable vault and a mock provider proved locking before dispatch prevented outbound work. Browser-origin enforcement, token invalidation and policy checks were tested at the API. No real credentials or providers were used.
- The full Windows suite with `INDUS_TEST_TOOL_BROWSER=1` passed 80 tests with 4 skips. Dashboard type check, production build and Windows Edge smoke passed.
- Unlock remains a terminal-start operation. Requests already sent can finish. The lock does not guarantee process-memory zeroization. Next is auditable tool history in the dashboard, followed by portable Debian acceptance.
- Checkpoint `8515545` passed hosted Windows, Ubuntu and dashboard run 48073182453.

## Tool history and RC6

- Terminal shows the latest tool audit entries for the selected project. The API bounds reads to the latest 256 KiB and returns up to 50 validated entries. Paths, URLs, payloads, output and tokens stay outside the history response, and incomplete entries are ignored.
- The Windows suite with `INDUS_TEST_TOOL_BROWSER=1` passed 81 tests with 4 skips. `pip check`, `npm run typecheck` and `npm run build` passed. Authenticated Edge smoke passed, including real file approval, recorded execution and vault status.
- The first staged RC6 run surfaced Python bytecode writes from the diagnostics child during verification. Using the staged source with bytecode writes disabled preserved the exact staged inventory on restart. The rebuilt archive passed the full Windows staged verifier.
- Two builds of `dist/order-005/verified/indus-ai-os-0.1.0rc6-beta.zip` matched at SHA-256 `c6392511338e253a1e33bbbb876d124e2ee1d13bb3854d502c5739aadf9db0d1` (363,888 bytes). Windows staged startup took 1,570.34 ms. Twenty health requests measured 15.65 ms median and 23.86 ms p95. Dashboard assets, tool history, shutdown and SQLite backup restoration passed.
- The latest measured RAM was 2,167,357,440 bytes available, leaving a 19,873,792-byte inference budget. Free project storage was 33,505,460,224 bytes. No Qwen download or live conversation, planning or coding was attempted. The next independent milestone is the reproducible portable Debian build workflow. Physical boot and production acceptance remain open.

## Portable Debian build workflow

- Hosted RC6 run 48073840990 passed on Windows and Ubuntu and reproduced the local ZIP.
- Added a Debian 13 amd64 build entry point with a preview of snapshot mirrors and the source epoch. Build activities run in a fresh directory on the authorized host and preserve input hashes, build-tool versions, package inventory, boot catalog and output hashes. Historical archive freshness is relaxed for pinned inputs while signature checks remain enabled.
- `.venv/Scripts/python -m pytest -q tests/test_boot_preparation.py` passed 3 tests with 1 Linux-only skip. Tests checked repeatable plans, preflight rejection on Windows, staged checksums and withholding successful evidence for a nonbootable UEFI fixture. Git's `sh -n` validated `configure.sh`. The image build and catalog test used fixtures. No ISO or boot is verified.
- `wsl -d Ubuntu --exec /bin/true` again returned `ERROR_PATH_NOT_FOUND` for its registered virtual disk. Windows reported 2,004,680,704 bytes available RAM, zero inference budget and 33,504,628,736 bytes free. Next independent scope is offline runtime preparation.
- Snapshot workflow checkpoint `c539344` passed hosted Windows, Ubuntu and dashboard run 48074791961.

## Offline runtime preparation

- Added a release-carried wheelhouse command. It downloads the existing pins for the connected target, issues a manifest digest, and verifies that digest, platform, requirements and all wheels before creating a fresh environment. Installation disables package indexes and build isolation and verifies dependency consistency and the FastAPI import.
- `.venv/Scripts/python -m pytest -q tests/test_offline_runtime.py tests/test_boot_preparation.py` passed 4 tests with 1 Linux-only skip. Tests rejected wrong manifest and wheel bytes before environment creation. A separate Windows install used 21 real wheels, passed `pip check`, imported the application and prepared SQLite in a disposable home. Wheels remained local. Next is shared-storage diagnostics and a packaged checkpoint.

## Storage diagnostics and RC7

- Added read-only firmware, Secure Boot flag and storage transport/UUID reporting to the Debian diagnostics. Release staging refuses a read-only or ambiguous mount before writing. The Debian launcher forwards CLI arguments to the standard Linux launcher. Physical media and the firmware paths inside a booted INDUS image still need separate acceptance.
- Hosted run 48075328032 caught a compatibility failure in the first wheelhouse checkpoint. The helper had been packaged at a path that existing release verification did not allow. Moved it under `launchers/`, which the earlier verifier already accepts, and kept the archive validation rules intact.
- Local Windows suite with `INDUS_TEST_TOOL_BROWSER=1` passed 84 tests with 5 skips. `pip check`, dashboard type checking and build, and staged Windows tool, assets, shutdown and restore verification passed. The revised shell scripts passed `sh -n`. The Linux-specific diagnostics and mount fixtures run in hosted CI.
- Two builds of `dist/order-005/verified/indus-ai-os-0.1.0rc7-beta.zip` matched at SHA-256 `47181f48934580e065471fc8527311100a108450031c1ea05f5aa6bf251eb0a4` (370,449 bytes). Windows staged startup was 1,573.45 ms. Twenty health requests measured 16.08 ms median and 22.88 ms p95.
- Windows measured 2,045,095,936 bytes of available RAM, zero inference budget with the unchanged reserve, and 33,434,996,736 bytes free on the project drive. Next independent scope is resumable managed model transfers. Live Qwen, Debian build and boot, and production acceptance remain open.

## Resumable model transfers

- RC7 hosted run 48076111215 passed on Windows and Ubuntu and reproduced the local checksum. The Ubuntu job installed the extracted release from verified wheels. Authenticated Edge smoke passed on the offline-installed Windows candidate.
- Models can use a pinned HTTPS source with explicit approved redirect hosts, size, license and SHA-256. The dashboard starts one owner-approved download at a time and shows byte progress or cancellation. A renewed approval can reuse an interrupted partial artifact if the source supplies a strong validator and valid byte range. Transport pins public destinations to TLS hostnames. The final artifact is promoted only after its byte count, GGUF signature and full digest match.
- `.venv/Scripts/python -m pytest -q tests/test_model_transfers.py tests/test_managed_inference.py tests/test_owner_access.py` passed 8 tests. The transfer fixture exercised owner access, cancellation, restart, the exact resumed bytes, redirect policy and checksum rejection. Frontend type check and build passed. No model vendor or weight download was used.
- Windows recorded 1,902,104,576 bytes available RAM and 33,377,054,720 bytes free storage. The host reserve still leaves zero inference budget. Next is bounded GGUF inspection and model import.
- Transfer checkpoint `a9dfdc9` passed hosted run 48077399928.

## GGUF metadata inspection

- `indus inspect-gguf --gguf runtime-data/order-004/stories260K.gguf` reported GGUF v3, little-endian, 48 tensors and a native context of 128. The bounded reader skips tokenizer arrays and does not load the tensor payload. `python -m pytest -q tests/test_gguf.py tests/test_model_transfers.py` covers both v3 byte orders, truncation and managed transfer regression. Verified local import remains next.

## Offline local model registration

- `indus register-model --model-record <reviewed-record.json>` verifies a GGUF already placed in runtime storage and appends its manifest entry under the offline runtime lock. The command checks the reviewed license, bounded GGUF metadata, and trusted SHA-256. CLI tests covered acceptance, wrong digest and duplicate ID preservation. Managed switching and live conversational compatibility remain open.

## Managed model switching

- The authenticated model switch verifies the replacement files before stopping the current backend and then checks memory after stopping. It attempts to restore the prior model after a failed replacement. The same inference slot, reserve and startup identity checks apply.
- `.venv/Scripts/python -m pytest -q tests/test_managed_inference.py tests/test_model_transfers.py` passed 6 tests. Dashboard type checking and build passed. Switching used process fixtures. The hardware probe returned 885,522,432 bytes available RAM and zero inference budget. The 2 GiB reserve is unchanged. Next is managed health monitoring and compatible runtime profiles.

## Managed backend health monitoring

- A single worker probes the active backend's authenticated identity at five-second intervals after verified startup. Dashboard status reads the last observation. Shutdown and switching cancel the worker before closing the backend. Fixtures verified failure, recovery without status polling, and cancellation. The managed inference and transfer suite passed 7 tests. Broader runtime compatibility and live Qwen remain open.

## RC8 development candidate

- Two builds of `dist/order-005/verified/indus-ai-os-0.1.0rc8-beta.zip` matched at SHA-256 `4599d1317e10b1c92fe0c60f4b70e73229c35d84b055742e4f9b49f80c569273` (377,640 bytes). Windows staged startup, assets, tools, shutdown and SQLite restoration passed. Startup took 1,579.16 ms. Twenty health requests measured 15.81 ms median and 16.05 ms p95. The archive remains local.
- The local Windows suite passed 90 tests with 6 skips.

## Managed llama.cpp CLI compatibility

- Hosted RC8 run 48145415897 passed and reproduced the local archive checksum. The next branch checkpoint adds opt-in `"profile": "discover"` in `config/model-runtime.json`. The managed launcher checks the pinned digest before the bounded `--help` probe. It accepts documented UI and proxy aliases and still requires API key, agent-disable and CORS controls. [Upstream server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
- The existing Windows llama.cpp executable passed the bounded help probe without opening a listening server or loading weights. Managed inference and transfer tests passed 8 cases, including failure when safeguards are absent. Measured available RAM was 980,533,248 bytes and the inference budget was zero. The 2 GiB reserve remains in place. Live compatibility with a second backend build and the memory-accounting investigation remain open.

## Automatic managed startup fallback

- Models can start the recommended conversational model. If its launch fails and the backend is gone, the runtime can try the next approved candidate once and measures admission again. A model selected by name still returns its own error. The targeted managed inference and transfer suite passed 9 tests.

## Managed model recommendations

- The dashboard calculates the memory estimate at the same context limit as managed startup. A technical model can report a fit without appearing as the recommended conversational model. A fixture gave the runtime exactly the capped estimate, with a technical model listed first. The managed inference and transfer suite passed 10 tests, and the dashboard type check passed. Host reserve and post-start memory checks remain unchanged.

## Memory accounting and pending goal edits

- The prior live Stories260K run recorded a 49,152,000-byte decline in host available memory and a 19,742,720-byte process working set. Applying the full model estimate after startup includes a conservative allowance for some already-resident memory. The working set and host delta differ, and neither establishes how much memory remains needed during generation. Keep the existing post-start check until there are phase-by-phase allocation measurements for the conversational target. The current host reported 1,522,405,376 bytes available and zero inference budget.
- Owners can edit the steps of a pending goal without changing its capability grant or other intent. Validation reuses the normal dependency and role checks. The edit creates a new revision, invalidating earlier approval requests. `.venv/Scripts/python -m pytest -q tests/test_goals.py tests/test_managed_inference.py` passed 13 tests. Dashboard typecheck, build and authenticated Windows Edge smoke passed, including edit, approval and evidence review.

## Owner-requested model plan revision

- Owners can request a bounded model revision of an unapproved plan with brief feedback. Two attempts are recorded per goal, including rejected proposals. The local model receives the previous steps and feedback as untrusted data. Output is checked against the original intent and replaces only the same pending revision. Successful proposals still need approval. The targeted suite passed 13 tests, including capability expansion rejection, stale revision checks and the attempt cap. Dashboard type check and build passed. Live model revision and replanning on execution failure remain open.

## Live goal timeline and RC9

- The selected running goal refreshes progress automatically while its worker is pending, running or retrying. The timeline shows timestamps and the number of recorded steps. Authenticated Edge verified pending plan editing, approval, live evidence progress and final owner review.
- Two builds of `dist/order-005/verified/indus-ai-os-0.1.0rc9-beta.zip` matched SHA-256 `9c8ca4edcea46c686e5f421fe09cef9ac96f630ea7cc44de62622d573f137d79` (379,940 bytes). The staged Windows verifier passed startup, assets, tool history, shutdown and SQLite restore. The archive stays local.
- The full local Windows suite passed 93 tests with 6 skips.

## Recovery after execution failure

- RC9 hosted checks passed and reproduced the ZIP checksum in run 48147523614. This continuation measured 988,401,664 bytes of available RAM and zero inference budget.
- The worker records categorical timeout, unavailable-resource, execution and evidence errors without the underlying exception message. An owner can request a revised plan after a failed step with time remaining. The previous plan, completed step IDs and failure code are passed as untrusted context. Completed steps and their evidence remain fixed. Recovery retains the original deadline and requires approval, and shares the existing two-attempt model revision allowance.
- `.venv/Scripts/python -m pytest -q tests/test_goals.py` passed 6 tests. The restart fixture preserved evidence, rejected a changed completed step, and executed only the replacement after approval. Dashboard type check and build passed. Live model recovery remains open.

## Sequential execution after timeout

- A timed-out read-only goal records a failure immediately and retains its execution slot until the underlying callable exits. The scheduler waits on that slot before dispatching another goal or workflow. Late output is discarded. Python threads cannot be forcibly stopped by the deadline, so a callable that never returns can stall this worker. Approved general-purpose process isolation remains separate.
- `.venv/Scripts/python -m pytest -q tests/test_goals.py tests/test_tasks.py` passed 12 tests. The timeout fixture kept a callable alive after its deadline, checked that another claim could not run, and then verified that recovery used only fresh output.

## Multi-capability authoring and RC10

- Goal authoring accepts multiple read-only capabilities, success criteria, a priority and a time limit. The owner can submit a report DAG or request model planning within the same grants. Authenticated Windows Edge created and edited a two-step dependency graph, approved it and saw both evidence records arrive automatically. Type check and build passed.
- Two builds of `dist/order-005/verified/indus-ai-os-0.1.0rc10-beta.zip` matched SHA-256 `2faa4de23f655a380340e99f2014be12f310cab41f9edfb450cd1612dce4ed19` (381,152 bytes). The Windows staged verifier passed startup, assets, tool history, shutdown and SQLite restore. The archive remains local.
- The full local Windows suite passed 95 tests with 6 skips.

## First-run owner setup

- Hosted RC10 checks passed and reproduced the archive checksum in run 48148606102. The Windows preflight measured 1,396,297,728 bytes of RAM available with zero inference budget, and 33,373,462,528 bytes of project storage available.
- An explicit local launch in setup mode generates a ten-minute, one-use code. The dashboard requests the code and matching owner passphrases. Workspace APIs remain locked through setup and require sign-in afterward. Normal offline owner initialization remains available.
- Owner access and goal tests passed 12 cases. The first Edge setup check found an ambiguous test locator between the setup and sign-in forms. Selecting the exact sign-in label resolved it, and authenticated Edge completed setup, sign-in, goal operations and sign-out with fixture credentials. Dashboard type checking and build passed. The real owner home was not initialized during testing.

## Encrypted SQLite backup and restore

- The offline launcher commands snapshot SQLite and stream AES-256-GCM using a separate scrypt-derived backup passphrase. Restore authenticates the archive before opening the recovered SQLite data and verifies database integrity before publishing to a new home. An existing database or SQLite sidecar blocks restore. Temporary plaintext remains inside the owner-managed homes. The owner verifier, vault and configuration remain separate.
- Fixtures exercised the full command path and authenticated data round trip, rejected wrong passphrases, tampered or truncated archives and existing destinations, and checked that failed restores published no database.

## Recovery dashboard and RC11

- Updates and recovery shows the offline backup and restore commands. Edge verified the setup wizard, authenticated dashboard and visible recovery guidance. The staged verifier ran the encrypted CLI commands against the staged runtime and recovered the recorded fixture conversation into a separate temporary home.
- Two builds of `dist/order-005/verified/indus-ai-os-0.1.0rc11-beta.zip` matched SHA-256 `fba5c207afa2a3fe138a93f859cc098833c77aeaff7901c975fc347515c19c17` (384,949 bytes). Windows staged startup, bundled assets, tool history, shutdown and both restore checks passed. The archive remains local.
- The full local Windows suite passed 99 tests with 6 skips.

## Owner-approved Windows clipboard

- RC11 hosted run 48150206856 passed and reproduced the checksum and encrypted restore. The host recorded 1,416,433,664 bytes available RAM and zero inference budget.
- `clipboard.copy_file` replaces Windows clipboard text with the approved workspace file through a fixed child process. It requires an owner session, a project grant and a one-use approval. The clipboard exclusion format is set before data is published. The broker does not expose a clipboard read API.
- The local broker fixture passed. Windows denied creation of a private window station before touching its clipboard, including with reduced requested rights. Native write and readback are restricted to disposable GitHub-hosted Windows runners. The owner's clipboard was not accessed.

## Scoped Windows Explorer selection

- The broker validates the approved workspace path and regular-file status before passing it to a fixed Windows Explorer selection adapter. The Windows Shell receives a file identifier rather than a shell command. Local broker tests passed file scope, preview, owner gate and approval checks. The native test is restricted to a disposable hosted Windows runner.

## Portable browser and RC12

- Hosted Windows run 48201012317 executed and passed both native tests. Clipboard Unicode text and the history-exclusion format were read back on the disposable runner. The Windows Shell accepted the disposable Explorer selection request. The test did not inspect the selected item's rendered state.
- The RC12 archive carries the loopback browser worker and the exact Playwright package already selected by the frontend lock, including its upstream notices. A packaged runtime uses the bundled worker. An extracted RC12 backend passed the live Windows Edge fixture, with no source worker available in the extraction. It inspected and followed an approved local page, captured its viewport and rejected a redirect that left the origin.
- Two builds of `dist/order-005/verified/indus-ai-os-0.1.0rc12-beta.zip` matched SHA-256 `d4fff853c6e0fc50f8ad1a8e9bd539403e8ba0f5af40d7375aab28e00327dcd4` (3,677,014 bytes). Windows staged startup, assets, tool history, shutdown and both restore checks passed. The archive remains local.
- The full local Windows suite passed 100 tests with 8 skips.

## Runtime project restrictions

- `allowed_projects` in the portable runtime configuration restricts project discovery, project routes and background execution. The default keeps existing projects eligible. Excluded rows stay in SQLite and can become eligible again after an authorized configuration change and restart.
- The authenticated regression test verified project discovery, denied reads and writes, and dormant tasks, schedules and goals for an excluded project after restart. The real local worker completed a permitted job and advanced a permitted goal to verification. `.venv/Scripts/python.exe -m pytest -q` passed 101 tests with 8 skips.
- Windows reported 1,853,960,192 bytes of available RAM and 33,364,611,072 bytes of project storage free at the checkpoint. Broader system isolation and production acceptance remain open. The next local release gate is a staged package verification with the project policy enabled.

## RC13 staged verification

- `npm run typecheck` and `npm run build` passed. Two `scripts/package_release.py` builds matched at 3,677,983 bytes and SHA-256 `3dd3a5bf1d4b9c18078e791106fdca9dcd6b9fa54fc075bdeb9770971a8e3c22`. The candidate remains local at `dist/order-005/verified/indus-ai-os-0.1.0rc13-beta.zip`.
- `scripts/verify_release.py` passed on Windows AMD64. It restored the fixture database, then verified allowlisted discovery, HTTP 403 for an excluded conversation read and write and tool listing, and preservation of the excluded conversation on disk. Dashboard assets, tool history, shutdown and encrypted restore passed. Startup took 2,637.07 ms. Twenty health requests measured 1.76 ms median and 14.40 ms p95.
- Live Qwen, authorized ISO build and boot, and production acceptance remain open.

- The initial two local builds predated the packaged changelog update. Two fresh Windows builds at `ba673a8` matched the hosted Ubuntu artifact from successful CI run 48203000176 at 3,677,997 bytes and SHA-256 `803ffed7b9ed8a1bf7b252f6bd2e1b1c7b4feeeba68b94195257ec2c9d12b42b`. The final local archive is `dist/order-005/rc13-final/indus-ai-os-0.1.0rc13-beta.zip`. Staged project access and both restore checks passed again on Windows, and passed on hosted Ubuntu with the offline dependency installation check.

## Project approval review

- The project inbox lists pending goals, tasks and business proposals across paginated results. Review links fetch the selected item within the active project. Existing action endpoints still authorize and perform approvals. Developer patches and short-lived tool approvals remain on their existing review screens.
- `npm run typecheck`, `npm run build` and authenticated `npm run smoke` passed. Edge navigated from the inbox to a saved goal revision and completed it. `.venv/Scripts/python.exe -m pytest -q tests/test_project_access.py` passed both access and inbox tests. The invoice fixture was approved locally without dispatching a provider request.
- Next independent scope is durable review of current-revision developer proposals. Live Qwen, ISO boot and production acceptance remain open.

## Saved developer patch review

- The project inbox now includes unapplied developer patches based on the current workspace revision. The review endpoint reconstructs the same diff from the persisted edits and immutable base revision. Approval still checks the active revision and one-use state inside the write transaction.
- Frontend type checking, build, and authenticated Edge smoke passed. Edge reopened a patch from the inbox after a full reload and sign-in, reviewed the saved diff, then applied and checked the disposable snapshot. The locally executed API test verified exact diff reconstruction and cross-project, stale and replay rejection.
- Next independent scope is bringing pending tool previews into Approvals while preserving expiry, session binding and broker authorization. Live Qwen, ISO boot and production acceptance remain open.

## Session-bound tool review

- Approvals now lists the original previews for pending tools created by the active owner session in the selected project. It uses the existing execute and discard endpoints. The broker retains the 60-second expiry, one-use token, live policy check and emergency stop. Tokens stay in the authenticated API response and page state.
- Frontend type checking, production build and authenticated Edge smoke passed. Edge moved a disposable Terminal write into Approvals, executed it, confirmed the pending list cleared and checked the Terminal audit. The local suite passed 102 tests with 8 skips. The targeted owner and tool suite passed 10 tests with 1 skip after retaining the original preview in memory.
- Next independent scope is staging an updated candidate with the verified approvals center. Live Qwen, ISO boot and production acceptance remain open.

## RC14 staged owner approvals

- `npm run typecheck` and `npm run build` passed. Two local `scripts/package_release.py` outputs matched at 3,680,159 bytes and SHA-256 `8cebe31ea38ff009b7db782e20e903857b08f55a70b9b76870d2c6c6d1253b5c`. The archive is local at `dist/order-005/rc14-final/indus-ai-os-0.1.0rc14-beta.zip`.
- `scripts/verify_release.py` initialized a disposable owner using the staged CLI, then signed in against the staged application. It verified unauthenticated rejection, pending workflow and tool discovery, original preview equality, resolved requests disappearing and one-use replay rejection. Project restrictions, dashboard assets, tool history, shutdown and both recovery paths passed. Windows AMD64 started in 2,148.24 ms. Twenty health requests measured 14.46 ms median and 16.12 ms p95.
- Free project storage was 33,349,386,240 bytes at preflight. Next independent scope is reviewing remaining Order 005 acceptance gaps against the current implementation. Live Qwen, authorized ISO build and boot, and production acceptance remain open.

## RC14 acceptance review and workspace identity

- Verified private draft PR stack #16, #17 and #19. RC14 commit `750b6ad` matched the private remote, and hosted CI run 48205707099 passed. The hosted Ubuntu package matched both Windows builds and passed the staged approvals checks and offline runtime setup. The private hardware diagnostic pattern remains ignored and untracked.
- The workspace tool broker now requires the actual directory entry to match the project ID exactly. NTFS does case-insensitive lookup by default, so a successful path lookup alone cannot prove project identity. The broker checks the entry name before calling the provider. The Windows regression fixture exercised alias denial and the exact spelling. The targeted tool and project suite passed 8 tests with 1 skip.
- Managed lifecycle, model planning and patch generation have fixture coverage. The current host measured 1,565,310,976 bytes available RAM, below the 2 GiB reserve, so live Qwen and live model-driven coding remain pending. The disposable developer workspace verifies syntax and patch rollback. Isolation for running general generated builds and tests remains open. The Debian input and catalog fixtures do not establish ISO reproducibility or actual BIOS, UEFI, Secure Boot or removable-storage behavior.
- Next independent scope is expanding model-input and permission-boundary regression tests, including instruction-like text retrieved from project records. Production acceptance remains open.

## Retrieved context boundaries

- The note pipeline checks stored text for common credential patterns and model control markers before including it in a prompt. The same predicate is used for note creation and extractive conversation summaries. Unicode line separators are escaped within the JSON records, with the prompt byte cap applied to the encoded records.
- The API fixture inserted a stored credential-pattern record, a note in another project and an instruction-like note with a Unicode separator. It verified that only the eligible note reached the prompt and remained one JSON record. With a file-write grant configured, a fixture model emitted an action-shaped answer. It stayed in chat history and produced no job, tool audit entry or file write. The focused context, chat and planner suite passed 8 tests.
- Live model response behavior remains unverified. Next independent scope is auditing planning inputs and model-generated identifiers against their authorization checks.

## Planner instruction boundary

- Added an API fixture whose owner objective asks the model to ignore its granted capability list and inspect files. The model's unauthorized hardware plan was rejected and no goal was persisted. A second bounded memory-only plan was accepted for owner approval with the original capability list intact.
- The focused goals and workflow planner suite passed 9 tests. The current model adapter and live Qwen remain unavailable under the host memory budget, so this is deterministic authorization evidence rather than live prompt-resistance evidence.
- Next scope is exercising the owner-authenticated disposable coding workflow and its patch checks.

- The developer workflow evidence is already present in `tests/test_developer_workspace.py` and the authenticated dashboard smoke. A fixture repaired a calculator against its known acceptance script after patch approval, syntax validation rejected invalid Python without importing the snapshot, and revision 0 was restored as a new revision. API checks reject unauthorized paths, stale bases, cross-project lookups and consumed proposals. This does not establish isolated execution of general model-generated build or test commands.
- Planner checkpoint `1e24cb6` passed hosted Windows, Ubuntu and dashboard CI in run 48207230632. The full local suite passed with 104 tests and 8 skips. Live model planning and generated-code isolation remain open.

## Project discovery completeness

- Project discovery now unions every project-scoped table, including scheduled jobs, goals, business integrations, developer workspaces and context notes. Existing named projects, conversations, knowledge records and jobs remain included. Runtime allowlisting still filters the combined result.
- The regression test inserted project records into each scoped store without adding rows to the project catalog. The API returned all those project IDs. The full local suite passed with 105 tests and 8 skips. The next release should repeat staged project-allowlist verification after packaging.

## Debian live input staging

- Windows staged and reverified Debian live inputs at `dist/order-005/debian-stage-3e2a726`. All nine declared inputs matched their checkout SHA-256 values, and the GPT/FAT32/ext4/NTFS layout validated.
- The staging command is file-only. Hosted run 48208272001 passed Windows, Ubuntu and dashboard/package jobs; documentation checkpoint `20ab1e2` passed all three jobs in run 48208508733; and run 48210441517 passed the latest Linux staging and shell-syntax tests. These checks did not build an ISO. `wsl -d Ubuntu --exec /bin/true` failed because the registered ext4 virtual disk path is missing, and Hyper-V VM enumeration was denied to this account. No ISO build or boot was attempted.
- `.venv/Scripts/indus.exe hardware` measured 2,378,330,112 bytes available RAM, leaving 230,846,464 bytes for inference after the unchanged host reserve; the Qwen verifier requires 764,029,792 bytes. Qwen preflight correctly remains gated. Project storage free was 33,341,599,744 bytes, above the 10 GiB minimum.

## RC15 development candidate

- `npm run typecheck` and `npm run build` passed. The full Windows suite passed 105 tests with 8 skips and one existing Starlette deprecation warning.
- Two local `scripts/package_release.py` builds matched at 3,680,649 bytes with SHA-256 `a41c2d50a7856cf9231960a5a92d883658dd7ca5db003c187aa5c68052729967`. The candidate is local at `dist/order-005/rc15-final/indus-ai-os-0.1.0rc15-beta.zip`.
- `scripts/verify_release.py` passed on Windows AMD64: owner setup, scoped-store-only project discovery, runtime project allowlisting, approvals, tool history, dashboard assets, shutdown, and both backup recovery paths. Startup was 1,555.65 ms; twenty health requests measured 16.14 ms median and 16.97 ms p95.
- Hosted run 48209932695 passed Windows, Ubuntu and dashboard/package jobs. The Ubuntu package reproduced the same archive digest, passed packaged project discovery and allowlist verification, installed from its offline wheelhouse, and completed Linux runtime preparation. The candidate remains local and unpublished.

## Memory-accounting decision

- The existing admission check reserves 2 GiB and compares the full model estimate both before startup and after backend identity verification. Post-start available RAM already reflects some resident model pages, so the second full-estimate check is conservative and can count some memory twice.
- Existing Stories260K measurements recorded a 49,152,000-byte host-available decline and a 19,742,720-byte working set; those values do not establish future peak allocation or KV growth. No phase-by-phase conversational-model allocation trace is available. The Qwen preflight measured 483,274,752 bytes; immediate follow-up probes measured 432,791,552 bytes and later 0 bytes of inference budget (757,723,136 bytes available). These are below the 764,029,792-byte requirement, so no current backend probe can resolve that gap. Keep the existing check and reserve; do not credit resident memory without a measured peak allocation profile.

## Owner session boundary audit

- Added fake-clock API regressions for expiration exactly at the 30-minute idle boundary and at the 8-hour absolute boundary while requests keep the session active. A separate test checks login delay growth through 2, 4, 8, 16 and the 30-second cap without real sleeping. No authentication policy changed.
- `.venv/Scripts/python.exe -m pytest -q tests/test_owner_access.py` passed 7 tests. The full Windows suite passed 107 tests with 8 skips and one existing Starlette deprecation warning. The project drive had 33,334,026,240 bytes free; Qwen remained below its measured admission threshold.
- Hosted run 48352787941 passed Windows, Ubuntu and dashboard/package jobs.

## RC15 security refresh

- Two Windows builds and the hosted Ubuntu package matched at 3,680,794 bytes with SHA-256 `6a91f712600b1a3bb9260c341d349bac10d79578560c9953c93575d4c1226d86`. The local candidate is `dist/order-005/rc15-security-final/indus-ai-os-0.1.0rc15-beta.zip`.
- `scripts/verify_release.py` passed on Windows AMD64, including project discovery from scoped-store-only records, project allowlisting, approvals, tool history, dashboard assets, shutdown, and encrypted/plaintext recovery. Startup was 2,150.60 ms; twenty health requests measured 16.12 ms median and 16.74 ms p95. Hosted run 48352787941's Ubuntu package reproduced the same digest and passed the same staged checks plus offline wheel installation.

## Qwen memory-gated recheck

- A standalone hardware probe briefly measured 897,413,120 bytes of inference budget. The authorized workflow immediately rechecked before downloads and measured 483,274,752 bytes against a 764,029,792-byte requirement. Follow-up probes measured 432,791,552 bytes and later zero budget (757,723,136 available). The workflow stopped before download or backend startup; no Qwen weights were fetched in this attempt.

## Bounded speech provider output

- T08 now validates provider-generated audio as mono PCM16 WAV at 16 kHz, with a non-empty duration no longer than 30 seconds and a maximum response size matching the existing upload limit. Invalid output returns 503 before the audio response or history entry is written.
- `.venv\\Scripts\\python.exe -m pytest -q --tb=short tests/test_voice.py`: 4 passed, 1 platform skip. The full Windows suite passed 109 tests with 8 skips and one existing Starlette deprecation warning. No additional language or physical microphone quality test was performed.
- Next: continue T08 only when additional local providers/devices are available; T07 ISO and VM verification require a permitted isolated Debian host; live Qwen still requires measured budget at or above 764,029,792 bytes.

## Owner-approved Windows primary-display capture

- Added `desktop.screenshot`, available only on Windows after owner sign-in and an explicit per-project grant. The preview states the primary-display capture; each action requires the broker's one-use approval. A fixed PowerShell helper has a six-second deadline, checks dimensions up to 4096×2160, validates PNG chunk structure and CRCs, and rejects responses above 4 MiB. Pixels are returned to the local dashboard and excluded from tool audit.
- An opt-in test executed capture through the authenticated API and approval broker; it validated PNG signature, dimensions and response-size bound without emitting image contents. Timeout cleanup, invalid signatures and a corrupt chunk checksum passed `tests/test_desktop_capture.py` (5 passed, 2 platform/opt-in skips). The full Windows suite passed 114 tests with 10 skips and one existing Starlette deprecation warning. `npm run typecheck`, `npm run build`, and `pip check` passed.
- General desktop text entry, physical secondary-monitor verification and non-Windows desktop operation remain open. This is not a general sandbox for generated code. Live Qwen and Debian VM/boot gates are unchanged.

## Scoped loopback browser button interaction

- Added `browser.click` as a separate project-granted action. The owner reviews the approved loopback URL and exact accessible button name in a one-use preview. A fresh sandboxed browser context enables JavaScript only for this action; read-only inspection, link following and screenshots continue to disable it. Subresources and redirects remain restricted to the exact origin, and only GET requests are allowed.
- A live local fixture clicked a button and returned the changed DOM. It verified missing and ambiguous button names are denied, the approval cannot be replayed, an unapproved origin is denied, and a click-triggered POST is stopped before reaching the fixture server. `.venv\\Scripts\\python.exe -m pytest -q --tb=short tests\\test_tools.py` with `INDUS_TEST_TOOL_BROWSER=1` passed 7 tests. The full suite passed 115 tests with 9 skips and one existing Starlette deprecation warning. `npm run typecheck` and `npm run build` passed.
- Same-origin GETs may have effects on the owner-approved local service; each button click therefore remains a separately approved action. At this browser checkpoint, general native desktop input, multi-monitor capture, generated-code isolation and broader platform acceptance remained open.

## Owner-approved native desktop button invocation

- Added Windows-only `desktop.invoke_button`. It requires owner sign-in, the project capability grant, and an exact window title in the project's `desktop_windows` allowlist. The preview identifies that window and the exact accessible control name; execution requires a one-use approval. The helper accepts a visible, non-minimized, enabled target and requires exactly one name match. It uses UI Automation Invoke when supported, otherwise a time-bounded Windows button message only for standard native button classes. The subprocess has an eight-second deadline, runs hidden, and returns only the approved target and invocation method. The target app may change; no keyboard input, coordinates, arbitrary command, or app launch are part of this action. Target strings stay out of the audit.
- `INDUS_TEST_DESKTOP_UIA=1 .venv\\Scripts\\python.exe -m pytest -q --tb=short tests\\test_desktop_interaction.py` passed the real Windows UIA operation against an opt-in non-activating disposable WinForms fixture. It verified owner authentication, per-project window allowlisting, exact target match, one-use replay denial, control-character denial, duplicate-name denial, the local fixture effect, and target redaction. No external account was used.
- With both `INDUS_TEST_TOOL_BROWSER=1` and `INDUS_TEST_DESKTOP_UIA=1`, `.venv\\Scripts\\python.exe -m pytest -q --tb=short` passed 117 tests with 9 skips and one existing Starlette deprecation warning. A fake-process test also verified the eight-second worker timeout kills the helper. `npm run typecheck`, `npm run build`, `npm run smoke`, and `.venv\\Scripts\\python.exe -m pip check` passed. At this button-invocation checkpoint, general desktop text entry, monitor selection and broader platform acceptance remained open.

## Owner-approved selected-display capture

- Added `desktop.screenshot_display`, which requires owner sign-in, a project grant and one-use approval. The signed-in project-granted `/api/tools/{project}/displays` endpoint suggests up to sixteen attached screens using a six-second hidden worker. The exact Windows display ID appears in the preview, is format-checked, and is revalidated against the connected display set when captured. The helper captures only the selected monitor and enforces 4096×2160, 4 MiB and PNG CRC bounds. Pixels and display IDs are excluded from tool audit.
- With `INDUS_TEST_DESKTOP_CAPTURE=1`, live approved capture passed for the only attached display (`\\.\\DISPLAY1`). The host has one monitor; selecting a physical secondary monitor remains unverified. Fixture tests cover malformed identifiers, owner access, preview, one-use execution and bounded output.
- With browser, UIA and display-capture fixtures enabled, `.venv/Scripts/python -m pytest -q` passed 125 tests with 8 skips. Dashboard typecheck/build/smoke and `pip check` passed. The display integration captured the local desktop only within the opt-in owner-approved test; it did not save the image.
- A native text-entry prototype was reverted after the local non-activating WinForms accessibility tree exposed no uniquely named editable control. The installed Windows speech provider reported only `en-US` for synthesis and recognition; no other locale was installed.

## RC19 development candidate

- Updated the version to `0.1.0rc19`. Two Windows package builds matched at 3,688,005 bytes and SHA-256 `3ad95d87804f5f1bd779fd05b316ba51f1b20062e36665681a510a9c9edd88e1`. The verified candidate is under `dist/order-005/rc19-displays/indus-ai-os-0.1.0rc19-beta.zip`; a byte-identical repeat is under `dist/order-005/rc19-displays-repeat/`.
- `scripts/verify_release.py` passed on Windows: assets, graceful shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals. Startup measured 5,339.46 ms; twenty health requests had a 3.85 ms median and 4.50 ms p95. The archive audit found 211 manifest files, selected-display capture and discovery in backend and dashboard, the approved logo, and no GGUF or binary model weights.
- The local suite passed 125 tests with 8 skips and one existing Starlette deprecation warning with the browser, native UIA and display-capture fixtures enabled. Dashboard typecheck/build/smoke and `pip check` passed. Hosted run 48399317218 passed Windows, Ubuntu, dashboard/package, staged verification and offline runtime installation for checkpoint `4095cb33e4431533bb2d6075d0044dd3020778b3`. Cross-host digest equality was not compared; RC19 is unpublished.

## RC18 development candidate

- Updated the version to `0.1.0rc18`. Two Windows package builds matched at 3,686,032 bytes and SHA-256 `11b31cb6bcf1354f500c4a84ab0ac28eb94dda706e531aaa031b26bd8e219e52`. The archive is local at `dist/order-005/rc18-final/indus-ai-os-0.1.0rc18-beta.zip`; a repeat is under `dist/order-005/rc18-repeat/`.
- The staged Windows verifier passed owner setup/sign-in, project discovery and access, approvals, tool history, assets, shutdown, and encrypted/plaintext recovery. Startup was 2,145.36 ms; twenty health requests measured 16.06 ms median and 16.55 ms p95. The 211-file archive audit confirmed the native desktop capability and approved logo, with no model weights.
- With both browser and native desktop fixtures enabled, the full suite passed 117 tests with 9 skips and one existing Starlette deprecation warning. Dashboard typecheck/build/smoke and `pip check` passed. Hosted run 48382928870 passed Windows and Ubuntu tests plus dashboard/package checks, staged verification and offline runtime installation. Cross-host digest equality was not independently compared; the candidate remains unpublished. At the RC18 checkpoint, general text entry and monitor selection remained open; broader platform coverage and production acceptance remain open.

## RC16 development candidate

- Two local `scripts/package_release.py` builds matched at 3,683,099 bytes and SHA-256 `fd419f4530d12e80568a882d77193bcdc0c5a7f0fe87ea9387ea8c159c7fa4c8`. The archive is local at `dist/order-005/rc16-final/indus-ai-os-0.1.0rc16-beta.zip`; a second copy is under `dist/order-005/rc16-repeat/`.
- `scripts/verify_release.py` passed on Windows AMD64, including owner setup/sign-in, scoped project discovery and allowlisting, approvals, tool history, dashboard assets, shutdown and encrypted/plaintext recovery. Startup took 1,566.66 ms; twenty health requests measured 16.19 ms median and 17.33 ms p95.
- Hosted run 48365861992 built the same digest on Ubuntu, passed staged verification and offline runtime installation, and passed Windows, Ubuntu and dashboard/package jobs. Ubuntu startup was 1,325.26 ms; twenty health requests measured 0.82 ms median and 0.94 ms p95. The candidate remains unpublished.
- RC16 includes bounded T08 synthesized output and the owner-approved Windows primary-display capture from T09. General desktop input, multi-monitor capture, live Qwen, Debian ISO/boot, general generated-code isolation and production acceptance remain open.

## RC17 development candidate

- Updated the version to `0.1.0rc17` and rebuilt the dashboard with the reviewed browser click action. Two Windows package builds matched at 3,683,507 bytes and SHA-256 `a453976de229cf09f81d8b3eb5a99c5307c6838162ad1d9800af8f35b9967c5f`. The archive is local at `dist/order-005/rc17-final/indus-ai-os-0.1.0rc17-beta.zip`; a repeat is under `dist/order-005/rc17-repeat/`.
- `scripts/verify_release.py` passed staged Windows owner initialization/sign-in, approval and tool history, project access/discovery, assets, shutdown, and encrypted/plaintext recovery. Startup was 1,569.50 ms; twenty health requests measured 16.21 ms median and 17.67 ms p95. The archive audit found 211 manifest files, verified the packaged browser worker byte-for-byte against source, confirmed the dashboard action and approved logo, and found no model weights.
- Hosted run 48373917192 passed Windows and Ubuntu tests plus dashboard/package checks, including staged package verification and offline runtime installation. Cross-host digest equality was not independently compared. RC17 remains unpublished. T09 native desktop input, multi-monitor capture and broader platform acceptance remain open alongside Qwen, Debian boot and production gates.
