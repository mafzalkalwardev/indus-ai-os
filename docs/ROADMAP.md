# Roadmap
Dependencies are sequential by default; document exceptions.

- [x] T01 — Foundation: Create Python package, minimal FastAPI health endpoint, config loader, path resolution, pytest and CI; preserve logo. Acceptance: Health endpoint and config/path tests pass; clean install documented.
- [x] T02 — Hardware detection: Implement cross-platform hardware profile and resource budget, fixture tests. Acceptance: Reports available RAM, shared vs dedicated GPU, disk and OS; unknown fields explicit.
- [ ] T03 — Inference and model manager: Implement llama.cpp server adapter, model manifest, resource estimates, fallback, cancellation; mock tests then approved real model smoke test. Acceptance: Mock tests pass; real inference only marked verified with actual output. Status: implementation and mock tests complete; real-model smoke pending.
- [x] T04 — Chat and memory: SQLite migrations, conversation CRUD, streaming chat, model switch, export/delete. Restart, migration and project isolation passed with fixture inference.
- [x] T05 — Dashboard: React TypeScript UI with approved SVG, chat, hardware, models, settings and runtime status. Build, type checking and Windows Edge UI smoke passed. Future services display pending scope.
- [x] T06 — Portable launchers: Windows and Linux startup, relative paths, loopback, graceful shutdown, single-instance lock. Launcher path, shutdown and backup passed on local Windows and hosted Windows/Ubuntu.
- [ ] T07 — Bootable OS: Debian XFCE staging, GRUB/UEFI inputs, storage layout, diagnostics and installation/recovery guide prepared. ISO build and VM boot pending; physical USB test separately authorized.
- [ ] T08 — Voice: Windows en-US STT/TTS verified with synthetic WAV and browser capture. Local provider quality tests, physical microphones, additional locales and speaker identification remain pending.
- [ ] T09 — Tool broker: Scoped file and fixed-command tools, browser viewport and loopback navigation, permission checks, audit and emergency stop verified. General desktop control and native file manager smoke remain pending.
- [x] T10 — Agents and scheduler: Durable local workflow queue, role delegation, approvals, bounded retries, checkpoint/resume, schedules and reports. Restart recovery, cancellation and duplicate prevention passed.
- [x] T11 — Knowledge and research: Document indexing, cited retrieval and project isolation verified. Optional HTTPS import and embedding adapters are fixture-tested.
- [ ] T12 — Business integrations: Local invoice drafts and reports plus approved Gmail, Calendar, Mastodon scheduling and replies, HubSpot contacts and GitHub issue adapters. Mock integration and idempotency passed. Live account validation remains pending.
- [ ] T13 — Vision and creative: Bounded PNG, PCM and MP4 transforms verified with Windows FFmpeg. UTF-8/DOCX processing and native Windows en-US OCR passed. Linux FFmpeg/Tesseract, vision and generation models remain pending.
- [x] T14 — Self-extension: Declarative plugins, isolated fixture checks, verified release staging, offline activation and rollback. Permission and rollback tests passed. Staged beta launched locally on Windows.
- [ ] T15 — Release: The RC2 beta archive, reproducible checksums, security review and Windows/Ubuntu benchmarks and recovery checks are verified. Production acceptance remains open for the hardware, platform and security gates in the test matrix.
