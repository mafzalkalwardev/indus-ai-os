# INDUS AI OS overnight report

Session 003 delivered the private **0.1.0rc2 beta**. Windows and hosted Ubuntu checked the same package SHA-256 and successfully launched it, served the dashboard, shut it down gracefully and restored a conversation from backup. The candidate is for development review. Production acceptance remains open.

## Session and delivery

| Item | Result |
| --- | --- |
| Development interval | December 7, 2026, 21:36:39–22:32:14 EST. About 55 minutes 35 seconds through the final hosted verification. |
| Starting source | `d3228c66c4bd4905d9c406ec9ce3f07f157e5749` |
| Ending software checkpoint | `4bbbff4f89d9f29c0450997ce898a8405598ea17`. The subsequent documentation checkpoint is available on the same branch. |
| GitHub | [Private repository](https://github.com/mafzalkalwardev/indus-ai-os), branch `codex/portable-foundation`, [draft PR #16](https://github.com/mafzalkalwardev/indus-ai-os/pull/16). All 15 issues and milestones were created. The `main` branch remains at the initial foundation snapshot. Its original Windows CI failure was corrected on the development branch. |
| RC2 package | `dist/verified/indus-ai-os-0.1.0rc2-beta.zip`, 327,520 bytes. SHA-256 `98709ce27092927f58f7dbf2af21f26985d9bccadb6da5be180bb673473ec107`. Reproduced locally and byte-identical to hosted Ubuntu. |
| Publication | Verified source pushed privately. The ZIP and SHA-256 sidecar remain local. |

## Milestone status

| Stage | Verified result and remaining scope |
| --- | --- |
| T01 Foundation | Complete. Pinned Python environment, loopback API and Windows/Ubuntu regression. |
| T02 Hardware | Complete at the adapter scope. Windows and hosted Ubuntu probes passed. The portable external hardware environment remains untested. |
| T03 Inference | Implementation and mock checks complete. Real inference pending a compatible llama.cpp server, approved GGUF and sufficient available RAM. The final probe measured 1,769,373,696 bytes available and zero inference budget. |
| T04 Chat and memory | Complete. SQLite migrations, persisted history, CRUD, search, scoped export, SSE, model selection and failed/cancelled response handling. Text generation used fixtures. |
| T05 Dashboard | Complete at the current service scope. Dark teal React dashboard, approved logo and offline fonts, functional subsystem screens, keyboard and mobile navigation smoke. |
| T06 Portable launchers | Complete. Native Windows and hosted Ubuntu launch, relocated home, exclusive lock, shutdown, backup and restart passed. A physical removable-drive change remains an acceptance check. |
| T07 Bootable OS | Partially complete. Debian XFCE staging, BIOS/UEFI inputs, package and firmware inventory, approved branding, mount-aware runtime staging and recovery guide passed file-only checks. ISO build, VM boot, Secure Boot and physical external boot remain pending. No host bootloader or block device was modified. |
| T08 Voice | Partially complete. Native en-US SAPI recognition and synthesis passed a virtual-microphone test. Device selection, bounded WAV capture, silence and wake-word checks and transcript history are implemented. Physical capture, Urdu, Sindhi, Hindi, Linux speech and a real speaker provider remain pending. |
| T09 Computer control | Partially complete. Scoped files, allowlisted subprocesses, loopback browser, viewport screenshots, approvals, audit and emergency stop passed. Broader native desktop input, full-display screenshot verification and native file manager smoke remain pending. |
| T10 Agents and scheduling | Complete for the registered local roles and workflows. Tested SQLite approvals, checkpointing, sequential dispatch, retries, recurrence, deduplication, cancellation and restart recovery. |
| T11 Knowledge | Complete at the tested scope. FTS5, project isolation, citations and document persistence passed. HTTPS policy and embedding adapter used fixtures. |
| T12 Business | Partially complete. Invoice drafts and action reports plus five provider adapters tested with fixtures. Mastodon scheduling and replies were exercised with mock payloads. Live account verification remains separately authorized. |
| T13 Creative Studio | Partially complete. Windows FFmpeg 9.0.2 processed fixture images, WAV and MP4. UTF-8/DOCX extraction and browser studio smoke passed. Hosted Linux lacked FFmpeg. Tesseract, real vision and generation providers remain unverified. |
| T14 Maintenance | Complete for declarative plugins and offline release management. Digest, capability checks, staged release startup and rollback passed. Model artifact verification is available without downloading weights. |
| T15 Release engineering | Beta packaging, versioning, manifests, checksums, benchmarks, restore and the acceptance matrix are verified. Production readiness and official publication remain pending. |

## Verification

- **Windows local regression.** `python -m pytest -q` with all three native opt-ins passed 62 tests, with zero failures and one Linux-only skip. Native checks covered Windows en-US speech, Edge loopback tool operations and FFmpeg. FastAPI's test client emitted a Starlette/httpx deprecation warning.
- **Hosted CI.** [RC2 run 47979395384](https://github.com/mafzalkalwardev/indus-ai-os/actions/runs/47979395384) passed. Windows ran 59 passing tests and four capability/platform skips. Ubuntu ran 60 passing tests and three native-capability skips. The mount staging helper passed on hosted Ubuntu with a filesystem fixture. Ubuntu also built, staged and ran the exact same RC2 archive.
- **Frontend.** `npm run typecheck`, `npm run build` and `npm run smoke` passed. Edge exercised keyboard focus, 390 px layout, SQLite chat and export, citations, document extraction and speech capture with a virtual input.
- **Package measurements.** Windows startup 1548.43 ms, health median 15.63 ms and p95 16.25 ms. Hosted Ubuntu startup 1017.12 ms, health median 0.62 ms and p95 0.66 ms. Each measurement used 20 loopback requests on its own host and does not represent model throughput.
- **Security.** `pip check`, pinned-runtime `pip-audit` and `npm audit` passed. Reviewed tracked paths, outgoing diffs and credential patterns before private synchronization. The approved logo and tagline were preserved. The beta trusts the local OS user and stores runtime records in local SQLite. Owner authentication, an encrypted vault and broader desktop isolation remain production gates.
- **Dependencies and storage.** Used existing Python 3.12.10, Node 24.19, installed Edge, Windows SAPI and FFmpeg. Added pinned React, Vite, TypeScript, Playwright Core and local Inter/JetBrains Mono packages in the frontend environment and pip-audit 2.10.1 in an ignored audit environment. The frontend dependency tree measured 95.10 MiB, audit environment 39.46 MiB and Python environment 41.98 MiB. D: remained about 31.33 GiB free against the 10 GiB minimum. No global application, VM or model was installed.

## Start and resume

From the prepared Windows checkout run `./launchers/windows/start.ps1`. On Linux, after preparing the pinned Python 3.12 environment, run `sh launchers/linux/start.sh`. Open `http://127.0.0.1:8765/`. The local ZIP already includes the compiled dashboard. The [release guide](RELEASE.md) covers fresh installation and the [test matrix](TEST_MATRIX.md) records outstanding acceptance checks.

Resume at [the continuation prompt](../prompts/RESUME.md). The exact next mandatory gate is **T03 live inference** on an authorized host with a compatible llama.cpp server, an approved GGUF and enough remaining RAM after startup. Verify the gate with `indus hardware`, then run `indus infer --max-tokens 16` and a real chat stream. Keep the existing reserve. If those inputs remain unavailable, the next platform gate is the Debian image build and BIOS/UEFI VM boot on an authorized build host.
