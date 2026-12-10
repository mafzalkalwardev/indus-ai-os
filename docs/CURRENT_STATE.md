# Current state

RC23 managed-model path checkpoint, December 10, 2026: ManagedEngine now rejects GGUF artifacts outside runtime-data and home/models; regressions reject outside paths and confirm artifacts under both approved roots remain loadable. Focused managed inference tests passed 10 cases; full Windows suite passed 131 tests with 12 skips. Two local RC23 package builds matched at 14,916,873 bytes, SHA-256 fe6badf3df7a047d67e7faca70dbb8cce6fdf9fc2329e1b0a71b7e6ba66dffcb. Exact staged verification of dist/order-005/rc23-managed-model-path/indus-ai-os-0.1.0rc23-beta.zip passed on Windows AMD64 (startup 1,560.88 ms; 20 health requests measured 16.24 ms median and 16.92 ms p95; assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals). Hosted run 48450821404 reproduced the same Windows/Linux package digest and passed Windows/Ubuntu tests, dashboard checks, staged package verification and offline runtime installation; RC23 remains unpublished and production acceptance remains open.
Prior RC22 voice-cancellation candidate: two local packages and hosted Windows/Linux builds matched at 14,916,422 bytes, SHA-256 a1082e5f452dd3c33bd6e9a1141244073740703b8aab0a2d361f8394edf5af46. The installed Windows en-US speech round-trip and disconnect cancellation passed; hosted run 48449072273 passed CI. RC22 remains unpublished.

Current host recheck, December 10, 2026: `.venv/Scripts/indus.exe hardware` measured 1,661,526,016 bytes available RAM, zero inference budget after the preserved 2 GiB reserve, and 33,147,015,168 bytes free on D:. No Qwen attempt or model download was made.

RC21 development candidate, December 9, 2026: the archive `dist/order-005/rc21-shared-dashboard/indus-ai-os-0.1.0rc21-beta.zip` is 14,916,406 bytes with SHA-256 `0ece0429cedb12b82ea7a8df367eb822a91399277e6a18efc03684ea51dccf86`. Two local Windows builds matched. The verified dashboard build artifact from CI run 48444753368 was byte-identical to local `frontend/dist`. The exact archive passed `scripts/verify_release.py`: Windows AMD64 startup 1,579.94 ms; 20 health requests measured 16.20 ms median and 17.20 ms p95; assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals passed. Hosted run 48444753368 built matching Windows/Linux packages with the same SHA-256 and passed tests, dashboard checks, package verifiers and offline runtime installation. RC21 is unpublished and is not production-ready.

T08 voice locale check, December 9, 2026: `.venv/Scripts/python.exe -m pytest -q --tb=short tests/test_voice.py` with `INDUS_TEST_NATIVE_SPEECH=1` passed 5 tests. The installed Windows provider reports `en-US` for synthesis and recognition; its in-memory "Hello world" synthesis/transcription round-trip passed. API fixtures now assert that unsupported transcription and synthesis locales return HTTP 422 with an explicit unavailable-language message. This verifies synthetic English quality only; physical microphones and additional locales remain open.

Cross-platform package recheck, December 9, 2026: hosted run 48441200337 passed Windows/Ubuntu tests, dashboard checks and both package verifiers, but the final digest comparison found different generated frontend JavaScript assets and `index.html`. Later runs 48441266666 and 48442234218 passed digest comparison without frontend source changes. The intermittent mismatch's cause is not established; cross-platform package reproducibility needs another clean verification before release acceptance.

Shared-dashboard packaging checkpoint, December 9, 2026: CI now builds the dashboard once on Ubuntu, uploads the verified `frontend/dist` artifact, and downloads that exact build in the Windows package job after Windows typechecking. Actions are pinned to full commit SHAs. Hosted run 48443050162 passed Windows/Ubuntu tests, dashboard checks, both package verifiers, offline runtime installation and cross-platform package digest comparison. The mitigation removes independent platform bundling from the package comparison; the prior mismatch remains documented as an unresolved historical signal.

T09 implementation checkpoint, December 9, 2026: added the owner-approved `desktop.set_text` provider and dashboard flow. It uses an exact approved window title and one uniquely named, visible, enabled, non-password UIA Edit control; read-only fields and excessive or control/bidi text are denied both in the broker and provider. The approval preview displays the exact text, and audit history records only the action. Broker/provider fixtures pass, including direct-provider rejection before process launch. The embedded PowerShell passes the PowerShell AST parser without execution; live UI Automation remains unverified because the local command policy rejected launching the disposable UI target before execution. Final `.venv/Scripts/python.exe -m pytest -q --tb=short` passed 128 tests with 12 skips and one existing Starlette deprecation warning; dashboard typecheck/build passed. T09 hardening commit `7aa86bd797e954ae68d7199bf08f0a1bca57c8f6` passed hosted run [48440004487](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/48440004487): Windows/Ubuntu tests, dashboard checks, Windows/Linux package verification, offline runtime installation and package digest comparison.

Latest resource/platform recheck, December 9, 2026: `.venv/Scripts/indus.exe hardware` measured 1,915,031,552 bytes available RAM, zero inference budget after the preserved reserve, and 33,208,152,064 bytes free on D:. Qwen's configured GGUF is still absent. `wsl.exe --list --quiet` still lists Ubuntu, but its registered `ext4.vhdx` path fails `Test-Path`; no WSL repair was attempted.

Documentation reconciliation on December 9, 2026: corrected the README to distinguish verified Stories260K technical inference from still-gated conversational Qwen, and identified the verified unpublished RC20 archive and digest in the release guide. No local tests were needed for the documentation-only edit; hosted run 48413466566 passed Windows and Ubuntu tests, dashboard checks, staged Windows/Linux packages, offline runtime installation and package digest comparison. The next open roadmap item is T07 ISO build and VM boot evidence, which still requires an authorized isolated Debian/VM host; no such host is available in this environment.

T07 WSL probe on December 9, 2026: `wsl.exe --list --quiet` lists Ubuntu, but `wsl.exe -d Ubuntu --exec ...` fails before launching Linux because its registered `C:\Users\pc\AppData\Local\wsl\{98e26bf0-2d42-490a-aa78-376bcc62dfad}\ext4.vhdx` path does not exist (`Wsl/Service/CreateInstance/MountDisk/ERROR_PATH_NOT_FOUND`). No distro repair, installation, or system change was attempted. The existing Debian build workflow remains staged-input/shell-syntax verified only; ISO and boot acceptance are still pending.

T13 platform recheck: hosted Ubuntu run 48416942811 reported FFmpeg unavailable, so the conditional Linux media transformation suite did not execute. No system package was installed. Linux FFmpeg/Tesseract and live vision or generation providers remain unverified.

Windows isolation feasibility probes on December 9, 2026: `python scripts/_probe_appcontainer_network.py` and `python scripts/_probe_appcontainer_limits.py` (temporary scripts, both removed after execution) exited 0. Native profile create/delete and `TokenIsAppContainer=1` were verified. With an explicit environment block, the child was denied repository `README.md` access and loopback networking; a copied Python 3.12 standard runtime (`-I -S`, excluding site-packages) ran inside the profile. A second probe inherited only an explicit log-handle allowlist; an inheritable parent handle to the README was absent in the child. A one-process job blocked child creation, a 160 MiB process-memory limit rejected a 256 MiB allocation, a three-second process CPU-time limit terminated an infinite loop (exit `3221225540`), and closing the job handle terminated another child. Both disposable profiles were deleted. No generated project code or known-project acceptance test ran. A hard profile-storage quota remains unverified; read-only `fsutil quota query C:` returned `Error 5: Access is denied`, and no volume quota setting was changed. This is boundary/limit feasibility evidence, not generated-code sandbox acceptance. A prior tool-policy review rejected changing ACLs on a host-only sentinel; the repository README was used as a read-only negative-access fixture instead. Documentation checkpoint `4d6b2c1` passed hosted run 48425662579 (Windows/Ubuntu tests, dashboard, Windows/Linux staged packages and digest comparison).

Goal memory checkpoint, December 9, 2026: initial model planning can opt in to relevant project notes; replanning can separately opt in to project and matching-goal notes. Both API fields default to false and have separate dashboard controls. Retrieval is ranked from the objective, criteria and feedback, is bounded to 2 KiB, and excludes other goals' notes. The prompt marks retrieved memory as untrusted reference data, and the strict plan validator rejects unauthorized capabilities. `.venv/Scripts/python.exe -m pytest -q` passed 123 tests with 12 skips and one existing Starlette deprecation warning; `npm run typecheck` and `npm run build` passed. Fixtures exercised both default-off paths, project and matching-goal note retrieval, action-shaped text, unauthorized proposed capabilities, a valid retry and cross-goal exclusion. This is fixture evidence, not live-model retrieval acceptance.

Live Qwen preflight recheck, December 9, 2026: `.venv/Scripts/indus.exe hardware` measured 1,828,962,304 bytes available RAM and zero inference budget after the preserved reserve, below Qwen's 764,029,792-byte requirement. The configured Qwen GGUF is absent from `runtime-data/order-004`; the pinned runtime archive is present. `scripts/verify_live_inference.py` checks the measured budget before staging either artifact, so no live Qwen attempt or download was made.

Continuation check on December 9, 2026: `.venv/Scripts/indus.exe hardware` measured 2,339,561,472 bytes available RAM and 192,077,824 bytes of inference budget after the preserved host reserve, below the Qwen requirement of 764,029,792 bytes. D: has 33,276,284,928 bytes free. A renewed opt-in `tests/test_desktop_interaction.py::test_owner_approved_named_button_invokes_only_matching_fixture` probe tried a WinForms TextBox with an explicit AccessibleName. UI Automation exposed it as a blank-name Pane, so the exact editable target could not be resolved; the proposed text-entry code was removed without retaining unverified behavior. T09 remains open. Focused non-opt-in desktop/tool tests previously passed (7 passed, 2 skipped); native editable-field verification remains unsuccessful. RC20 package equality and hosted-check facts are recorded below.

Order 005 remains active on `codex/order-005-intelligence`. T09 includes the owner-approved `desktop.set_text` operation in addition to the exact-name button action, Explorer and clipboard operations, selected-display capture, and loopback browser actions. Text entry is limited to a unique visible, enabled, non-password UIA Edit control in an exact project-allowlisted window, uses ValuePattern, requires one-use owner approval, and previews the exact text without storing it in audit history. Broker/provider tests are fixture-backed; native UIA remains unverified. A physical secondary-display comparison is unavailable on this one-display host. T08's installed Windows provider reports only `en-US` for speech and recognition; additional-language and physical microphone quality checks remain pending. Live Qwen remains RAM-gated, and T07 ISO/boot checks need an authorized isolated Debian/VM host.

Order 005 continues on `codex/order-005-intelligence`. Managed conversational inference has fixture evidence and live Qwen remains RAM-gated. RC3 and Order 004 measurements below are historical. See [Order 005](DEVELOPMENT_ORDER_005_REPORT.md) and [current acceptance](ACCEPTANCE_MATRIX.md).

RC20 is the current local package candidate at `dist/order-005/rc20-lf-a/indus-ai-os-0.1.0rc20-beta.zip` (14,903,281 bytes; SHA-256 `9f269d076564b27073a536f92c3f9ececcdf2471ec47a7ffe56a5151911e09ae`). Two local Windows builds and hosted Windows/Linux builds matched. Fresh staged Windows verification of this exact archive passed assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals. Startup was 1,570.78 ms; twenty health requests measured 16.12 ms median and 18.29 ms p95. Hosted run 48410865073 passed Windows and Ubuntu tests, Windows/Linux package verification, dashboard typecheck/build, offline runtime installation and cross-platform digest comparison. RC20 remains unpublished; no model weights are included. RC19 evidence is retained below as historical.

The development branch adds an exact directory-name check for project workspace tools and rechecks stored context notes before including them in a prompt. Local API fixtures verified filesystem alias denial and that action-shaped chat output remains inert.

Goal-planning fixtures now verify that instruction-like owner text cannot expand the capability list enforced after model generation.

Project discovery includes IDs found in goal, schedule, business, developer and context records.

RC15 security checkpoint `0c6c560` passed hosted run 48352787941; documentation checkpoint `c2f1151` matches the remote and passed run 48355197288. The guarded Qwen preflight measured 483,274,752 bytes of inference budget; follow-up probes measured 432,791,552 bytes and then zero (757,723,136 bytes available). Qwen requires 764,029,792 bytes. The workflow stopped before downloads or backend startup. Project storage has 33,330,847,744 bytes free. Fake-clock API tests verify owner idle/absolute session expiry and capped login backoff.

## Debian staging follow-up, December 8, 2026

- At `bc0381b`, Windows staged the nine pinned Debian inputs under `dist/order-005/debian-stage-3e2a726`; all input digests and the GPT/FAT32/ext4/NTFS layout verified. GitHub run 48208272001 passed dashboard/package, Ubuntu and Windows checks. Later run 48210441517 also passed Linux staging and shell-syntax tests. Neither run built an ISO.
- WSL Ubuntu remains unavailable because its registered ext4 VHDX path is missing. The host has no authorized Linux build environment, so there is no ISO or VM boot evidence. Physical USB testing remains separately authorized. See [the Order 005 report](DEVELOPMENT_ORDER_005_REPORT.md).

Order 004 completed T03 live technical verification with Stories260K and the pinned llama.cpp CPU backend. The successful post-start budget was 271,753,216 bytes with the unchanged 2 GiB reserve. Real dashboard API conversation persistence passed. Next is Qwen conversational verification on a host that meets its separate RAM estimate. See [Order 004](DEVELOPMENT_ORDER_004_REPORT.md).

Owner authentication and the encrypted integration vault are available as offline opt-in configuration. The current owner home was left uninitialized so the owner can enter their own passphrases.

T01, T02, T04, T05, T06, T10, T11 and T14 are complete on branch `codex/portable-foundation` at the verified scope. T12 is fixture-verified and T13 native media smoke passed. The T15 beta is packaged and verified locally on Windows. Outstanding gates are listed in the acceptance matrix.

## T15 beta archive and recovery

- RC19 adds signed-in project-granted discovery of attached Windows displays and explicitly selected capture with owner sign-in, one-use preview and approval, connected-display revalidation, a six-second worker timeout, bounded dimensions and CRC-checked PNG. Local approval-based capture passed for `\\.\DISPLAY1`; the host reports one attached monitor, so physical secondary-display behavior remains unverified. The full suite passed 125 tests with 8 skips, with browser, desktop UI Automation, and display-capture fixtures enabled; dashboard typecheck/build/smoke and `pip check` passed. The staged Windows verifier passed assets, shutdown, backup restore, tool history, encrypted recovery, project access/discovery and approvals. Startup was 5,339.46 ms; twenty health requests measured 3.85 ms median and 4.50 ms p95. Two builds matched at 3,688,005 bytes with SHA-256 `3ad95d87804f5f1bd779fd05b316ba51f1b20062e36665681a510a9c9edd88e1`. Hosted run 48399317218 passed Windows, Ubuntu, dashboard/package checks, staged verification and offline runtime installation. RC19 remains unpublished. An attempted native text-entry action was reverted after WinForms UI Automation did not expose a uniquely named editable field.
- The installed Windows speech provider reports only `en-US` for both synthesis and recognition. No other language is available on this host.
- RC18 contains the owner-approved native desktop button capability. Two local Windows builds matched at 3,686,032 bytes with SHA-256 `11b31cb6bcf1354f500c4a84ab0ac28eb94dda706e531aaa031b26bd8e219e52`. Windows staged verification passed approvals, project access/discovery, dashboard assets, tool history, shutdown, and encrypted/plaintext recovery. Startup was 2,145.36 ms; twenty health requests measured 16.06 ms median and 16.55 ms p95. The 211-file manifest audit confirmed the native capability, approved logo and no model weights. Hosted run 48382928870 passed Windows and Ubuntu tests plus dashboard/package checks, staged verification and offline runtime installation. Cross-host digest equality was not compared; no release was published.

- RC17 contains the verified loopback browser click, rebuilt dashboard and approved logo. Two local Windows builds matched at 3,683,507 bytes with SHA-256 `a453976de229cf09f81d8b3eb5a99c5307c6838162ad1d9800af8f35b9967c5f`. The staged Windows verifier passed approvals, project access/discovery, dashboard assets, tool history, shutdown, and encrypted/plaintext recovery. Startup was 1,569.50 ms; twenty health requests measured 16.21 ms median and 17.67 ms p95. The manifest audit found 211 declared files, the updated browser worker and dashboard action, the approved logo, and no model weights. Hosted run 48373917192 passed Windows, Ubuntu and dashboard/package checks, including staged verification and offline runtime installation. No cross-host digest comparison was made; no release was published.

- T14 checkpoint `f6a8dc7` synchronized. Hosted run 47978412435 passed Windows, Ubuntu and dashboard checks.
- Hosted Linux verified the initial candidate at `68cf73d` in run 47978976426, including packaged launch, shutdown, assets and backup restoration. Startup measured 1019.55 ms. Twenty local health requests measured 0.88 ms median and 1.10 ms p95.
- The current local candidate is `dist/verified/indus-ai-os-0.1.0rc2-beta.zip` with SHA-256 `98709ce27092927f58f7dbf2af21f26985d9bccadb6da5be180bb673473ec107`. Two builds matched. It includes bounded-memory exports, a Debian application staging helper and Mastodon replies. No archive was published.
- RC2 Windows AMD64 passed startup, packaged assets, graceful shutdown and offline backup restore. Startup measured 1548.43 ms. Twenty health requests measured 15.63 ms median and 16.25 ms p95.
- Hosted RC2 run 47979395384 passed Windows and Ubuntu Python and reproduced the Windows ZIP digest. Ubuntu staged startup, shutdown and restore passed.
- RC3 adds built-in Windows OCR. `dist/verified/indus-ai-os-0.1.0rc3-beta.zip` is 328,573 bytes, SHA-256 `b7cc9f7277898a53a4c0a41302e8841338f83ce1fe7dc4a40b5ec2466e43d4e6`. Local and hosted Ubuntu builds matched. Windows and hosted Ubuntu staged startup, assets, graceful shutdown and restoration passed. See [the overnight report](OVERNIGHT_REPORT.md).

## T14 maintenance

- T13 checkpoint `8bcdca9` synchronized and passed hosted Windows, Ubuntu and dashboard jobs (47978001706).
- Declarative plugins run through a fixed isolated worker. Staging requires a trusted digest, compatible manifest, passing fixtures and established permissions. Release artifacts are pinned, checked and staged in version directories. Separate launcher selects them explicitly. Existing model artifacts can be verified by digest.
- Tests rejected unsafe archives, failed Python compilation, modified staged trees and plugin permission changes. Previously selected release and plugin were recoverable. The Windows Edge dashboard smoke passed. Next is a real candidate packaging and launch test.

## T13 creative studio

- T12 checkpoint `3df0174` synchronized. Integration tests used fixtures and executed zero real provider writes.
- The studio uses installed FFmpeg for PNG thumbnailing, WAV conversion, short MP4 clips and video frames. It extracts UTF-8 and DOCX text locally. Optional OCR, vision and generation interfaces report host availability.
- Windows native FFmpeg 9.0.2 passed image, audio, video and invalid input tests. Edge passed real local text extraction. Windows OCR recognized an en-US generated PNG through the API using the installed [Windows OCR engine](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine?view=winrt-26100). Linux FFmpeg/Tesseract and actual vision/generative models remain pending.

## T12 business integrations

- T11 checkpoint `4384f83` synchronized. Hosted run 47976923787 passed Windows, Ubuntu and dashboard checks.
- Added a durable approval ledger, local invoice drafts and action reports, and Gmail, Google Calendar, Mastodon, HubSpot and GitHub adapters. Two runtime switches, project account scope and explicit approval are needed to dispatch. Interrupted remote actions require owner reconciliation.
- Fixture tests passed request construction, enforcement, duplicate prevention and interrupted execution recovery. No real external account was used. Live account actions remain separately authorized.

## T11 knowledge and research

- T10 checkpoint `cc8275b` synchronized. GitHub run 47976174396 passed Windows, Ubuntu and dashboard checks.
- Project selection scopes chat, memory, tasks, tools and knowledge. SQLite FTS5 indexes bounded UTF-8 documents and returns source excerpts, digests and optional URLs. Embeddings are optional through a fixture-tested provider interface.
- Windows API regression verifies project isolation, source deduplication and restart persistence. Research HTTPS policy, public address resolution, pinned TLS hostname, HTML extraction and redirect denial were tested with a mock transport. Edge smoke verified real local indexing and cited retrieval.

## T10 durable tasks and schedules

- T09 checkpoint `3d987dd` synchronized. GitHub run 47975645996 passed Windows, Ubuntu and dashboard checks.
- The runtime starts one sequential worker. Three local workflow recipes delegate to hardware, memory and report roles. SQLite persists approvals, idempotency keys, task states, step results, retries, schedules and events. Interrupted claims can resume from the last saved step. Due schedules coalesce missed intervals and only execute while the runtime is running.
- Tests exercised approval, scoped retrieval, retry exhaustion, restart recovery, scheduled execution and cancellation. The UI exposes Agents and Workflows with state from the live local API.

## T09 scoped local tools

- T08 checkpoint `32aa4d9` synchronized. Hosted Windows, Ubuntu and dashboard checks passed on run 47975116838.
- Owner policy, one-use proposals, execution audit and emergency stop protect bounded file, fixed-command and approved loopback browser actions. Windows supports owner-approved primary-screen capture and explicitly selected connected-monitor capture; physical secondary-display testing and general native text entry remain pending.
- Browser interaction adds one separately approved click on a button with an exact accessible name. Scripts are disabled for read-only browser actions and enabled only in the fresh click context. The local fixture verifies absent and ambiguous names, one-use replay denial and that a click-triggered POST is blocked before it reaches the server. The opt-in browser tools test passed 7 tests; the complete suite passed 115 tests with 9 skips and one existing Starlette deprecation warning. Dashboard type checking and build passed.
- `desktop.invoke_button` is Windows-only and requires owner sign-in, a project grant, and the exact target window title in `desktop_windows`. It accepts one visible enabled control with an exact accessible name and supports UI Automation Invoke or standard native button messages; all other window targeting is denied. The opt-in fixture verified a local button side effect, duplicate target denial, unapproved title denial, control-character denial, replay protection and audit redaction. A fake-process test also verified timeout cleanup. The full suite with both browser and desktop fixtures passed 117 tests with 9 skips; dashboard typecheck/build/smoke and `pip check` passed.
- `INDUS_TEST_TOOL_BROWSER=1` with `.venv/Scripts/python -m pytest -q tests/test_tools.py` passed all 3 tests. Windows Edge used a temporary loopback site for inspection, link following, screenshot and escaping-redirect rejection. File scope, policy revocation, timeout and cancellation were verified separately.

## T08 voice

- T07 checkpoint `5a67cdb` synchronized and passed GitHub run 47974088631, including Linux staging shell checks.
- Added replaceable local speech and speaker interfaces, a Windows SAPI speech provider, PCM WAV validation and silence gating, an optional explicit wake word, and persisted transcript history. The browser asks for microphone access only after a user starts recording and can select a device.
- The live Windows provider synthesized and recognized “Hello world” in en-US. The Edge smoke exercised microphone capture, transcription and synthesis using a synthetic audio device, with no physical microphone capture.
- The installed provider exposes only en-US on this host. Urdu, Sindhi, Hindi, Linux speech, physical device tests and a speaker identification provider remain pending.

## T07 Debian boot preparation

- T06 checkpoint `4d2657f` synchronized. GitHub run 47973822305 passed the real launcher lifecycle smoke on Windows and Ubuntu, plus the dashboard build.
- Added file-only Debian 13 XFCE live-build staging and checksum verification, BIOS and UEFI configuration, approved branding, driver inventory, an explicit portable runtime entry, external GPT layout and recovery/install instructions.
- The Windows staging test passed. Linux shell syntax will be verified in CI. ISO build, VM boot, host driver acceptance, Secure Boot and external physical boot are pending. This host's WSL disk is missing and the external drive is unavailable.

## T06 portable launchers

- T05 checkpoint `c84db67` synchronized. Run 47973447157 passed hosted Windows and Linux Python checks and the Ubuntu dashboard build.
- Windows and Linux entry points verify the Python 3.12 environment, support portable homes, hold a per-data-directory OS lock and start foreground loopback Uvicorn. Offline prepare and verified backup use the same lock. The lock is released by process exit.
- `.venv/Scripts/python -m pytest -q tests/test_lifecycle.py` passed on Windows. The test used a changed working directory, a home with spaces, a shared storage alias, real HTTP, graceful shutdown, verified backup and restart persistence. WSL cannot attach its missing Ubuntu VHDX, so Linux execution is delegated to hosted CI.

## T05 dashboard

- T04 checkpoint `fe1a183` verified on GitHub. Hosted run 47972736934 passed Windows and Ubuntu Python checks.
- `frontend/` and `backend/indus/dashboard.py` add a same-origin dashboard with the approved SVG, real chat, memory, model inventory, host metrics and runtime settings. Future services display pending scope.
- Windows evidence: `npm run typecheck`, `npm run build` and `npm run smoke` passed with installed Edge. Smoke uses a real API and SQLite under a temporary home, confirms chat persistence when inference is unavailable, and checks export, responsive layout and all navigation destinations. `npm audit` reported zero known findings at the time of the check.

## T04 chat and memory

- `backend/indus/memory.py`, `backend/indus/chat.py` and existing runtime/manager integration add project-scoped SQLite storage, pagination, search, export, model selection and SSE. The database is initialized under configured `data_root`. Failed or cancelled completions may retain the user message and discard unfinished assistant output.
- `.venv/Scripts/python -m pytest -q`: 39 passed, with one Starlette TestClient deprecation warning. `git diff --check` passed. Tests exercise fixture generation, restart, migrations, scope isolation, export, deletion and host/origin guards.
- Initial GitHub CI passed on Linux. Windows failed because the live CLI test searched beside the Python interpreter. The test now uses the installation's scripts directory, pending hosted confirmation.

## T01 portable API foundation

- Host baseline: Windows 11 Pro, Intel Core i7-1165G7, Iris Xe, 8 GB installed RAM, roughly 460 MiB available initially and 1.60 GiB on recheck. D: had 26.85 GiB free and C: about 4.64 GiB. Python 3.12.10, Git 2.55.0.windows.5, Node 24.19.0 and npm 11.17.0 were observed.
- Files: `backend/indus/`, `pyproject.toml`, pinned requirements, `tests/test_foundation.py`, Python CI workflow, README and checkpoint docs.
- Windows evidence: `python -m venv .venv`; `.venv/Scripts/python -m pip install -r requirements-dev.txt -e .`; `.venv/Scripts/python -m pytest -q` (11 passed); `.venv/Scripts/python -m pip check` (clean). A live `indus --home` smoke from a different directory with a space in the home name returned HTTP 200 and the expected JSON on loopback. Branding diff and whitespace checks passed.
- GitHub Actions and Linux have no execution evidence at this checkpoint. No model or boot media has been installed.

## T02 hardware detection

Historical T02 checkpoint (`1cd7094`): T02 was complete and T03 was next. T03 was subsequently completed for real technical inference; see the Order 004 report and current roadmap.

- Files: `backend/indus/hardware/`, hardware CLI integration, hardware tests, README and checkpoint docs.
- Windows evidence: `.venv/Scripts/indus hardware` detected Iris Xe as shared with 0 dedicated bytes, 2,066,448,384 bytes available RAM and 28,776,804,352 bytes free storage. The model policy left zero RAM budget at that moment. `.venv/Scripts/python -m pytest -q` passed 19 tests, including Linux procfs/DRM fixtures, budget tests and a live Windows CLI test.
- `wsl.exe -d Ubuntu --exec python3 --version` failed because Ubuntu's registered VHDX path is missing. Linux hardware execution and hosted CI remain unverified. GPU memory fields are unknown when the platform cannot classify them. Windows CPU flags are currently unknown.
- At the original T02 inspection, `llama-server`, Ollama and Qwen were absent from PATH, no listener was found on the checked default inference ports, and the real T03 smoke still required a compatible backend, approved weights and sufficient RAM. This is historical environment evidence; it was later satisfied for Stories260K as recorded in the Order 004 report.


## T03 inference and model manager

- T02 checkpoint: `068a5d2`. Files: `backend/indus/inference/`, config/policy and CLI integration, pinned HTTP dependencies, inference tests, README and checkpoint docs.
- Windows evidence: `.venv/Scripts/python -m pip install -r requirements-dev.txt -e .` succeeded, `.venv/Scripts/python -m pip check` found no broken requirements, and `.venv/Scripts/python -m pytest -q` passed 35 tests. Mock coverage includes bad endpoints, GGUF estimates, insufficient RAM, context overflow, failed candidates, partial output and cancellation with response cleanup and slot reuse.
- A separate Windows process running `indus infer --home <temporary home> --max-tokens 16` from another working directory made the expected HTTP calls and streamed the fixture response. That smoke used a temporary RAM policy and a loopback fixture, with no actual model weights.
- At this initial T03 checkpoint, real-model smoke had not yet run. Order 004 later verified the pinned llama.cpp Windows CPU backend with Stories260K, real token streaming and cancellation, graceful shutdown, and persisted dashboard API conversation; see [the Order 004 report](DEVELOPMENT_ORDER_004_REPORT.md). Stories260K remains a technical fixture, not a conversational assistant. Qwen conversation and planning remain gated on sufficient measured RAM, as recorded above.
- Linux host execution and hosted CI were not run at this initial checkpoint. This historical note does not describe the later Order 004 or Order 005 CI results.

### Windows smoke preflight, December 7, 2026

- `.venv/Scripts/indus hardware` measured 1,485,463,552 bytes available initially and 1,373,016,064 on recheck. The 2 GiB host reserve left zero inference budget in both runs. The smoke needs at least 2.25 GiB plus the model and KV estimate available after backend startup.
- `Get-Command llama-server` and the repository artifact search found no backend or GGUF. A candidate for the next host is the [1.19 MB stories260K GGUF](https://huggingface.co/ggml-org/tiny-llamas/blob/def3e2dd70df35ecbf6403ea347de4c5977220c1/stories260K.gguf) paired with an [official Windows x64 CPU build](https://github.com/ggml-org/llama.cpp/releases/). No downloads or inference were performed because the RAM check failed.
- `.venv/Scripts/python -m pytest -q`: 35 passed. Next: rerun the preflight on a host that meets the RAM requirement, then perform the live smoke and proceed to T04.
