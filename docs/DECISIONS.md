# Decisions
- Approved: original circular teal logo with central I; preserve geometry.
- Proposed: portable application first, Debian boot integration later; Python/FastAPI, React, SQLite, llama.cpp; x86-64 first.
- Proposed: private Git, local-first, small models on 8 GB, no mandatory Docker.
- Proposed: 3 tasks/45 minutes session budget, two retries; adjust by owner.
- Pending: actual host specs, exact model releases/licenses, disk layout, voice quality, GPU backend, external API permissions.

- T03 starts with raw text completion and an owner-managed llama.cpp process. The manifest orders fallback routes and supplies KV/runtime estimates. Windows and Linux hardware reports expose GPU information, while this milestone budgets inference against CPU RAM only. Host-level server launch and shutdown are deferred to portable launchers.
- T03 retains its real-model smoke requirement. The attached development order asks to continue independent work with unavailable hardware, while the roadmap defaults to sequential dependencies. The T03 code and mock checks can be checkpointed independently of the live smoke. T04 remains behind the T03 verification gate.
- Overnight order 003 supersedes the earlier T04 sequence and standard session limit for this session. Independent milestones may proceed using T03's tested adapter while real inference remains pending. The project owner authorized a private GitHub remote and verified checkpoint pushes.
