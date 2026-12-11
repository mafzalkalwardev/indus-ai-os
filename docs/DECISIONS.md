# Decisions
- Approved: original circular teal logo with central I; preserve geometry.
- Proposed: portable application first, Debian boot integration later; Python/FastAPI, React, SQLite, llama.cpp; x86-64 first.
- Proposed: private Git, local-first, small models on 8 GB, no mandatory Docker.
- Proposed: 3 tasks/45 minutes session budget, two retries; adjust by owner.
- Pending: actual host specs, exact model releases/licenses, disk layout, voice quality, GPU backend, external API permissions.

- T03 starts with raw text completion and an owner-managed llama.cpp process. The manifest orders fallback routes and supplies KV/runtime estimates. Windows and Linux hardware reports expose GPU information, while this milestone budgets inference against CPU RAM only. Host-level server launch and shutdown are deferred to portable launchers.
- T03 retains its real-model smoke requirement. The earlier checkpoint deferred T04 under the roadmap's default sequential dependency order. The T03 code and mock checks were checkpointed independently of the live smoke.
- Overnight order 003 supersedes the earlier T04 sequence and standard session limit for this session. Independent milestones may proceed using T03's tested adapter while real inference remains pending. The project owner authorized a private GitHub remote and verified checkpoint pushes.
- Session 003 uses a beta archive of source and built UI with a separately prepared Python 3.12 environment. Debian Trixie's host Python does not replace that version. Boot configuration and the runtime staging helper are independently verifiable, while ISO creation and boot still require an authorized isolated environment.
- Release directories are selected through the base maintenance utility. Extension manifests declare bounded built-in operations. Arbitrary plugin code and automatic replacement of the trusted supervisor remain outside the beta.
- Order 004 preserves the 2 GiB inference reserve even when it blocks live acceptance. Owner access, the encrypted vault and fixture verification of read-only planning can proceed independently of live model output.
- 2026-12-09 reconciliation: the original T02/T03 snapshot in `CURRENT_STATE.md` said T03 real inference was not run. That statement was accurate only at its initial checkpoint and contradicted the later Order 004 Stories260K evidence. Keep the early environment and test details as historical evidence, label their timing, and point the current status to the Order 004 report. Qwen conversational verification remains pending its separate RAM gate.
