# Roadmap
Dependencies are sequential by default; document exceptions.

The [intelligence roadmap](INTELLIGENCE_ROADMAP.md) tracks Order 005 separately from these platform milestones.

- [x] T01 — Foundation: Create Python package, minimal FastAPI health endpoint, config loader, path resolution, pytest and CI; preserve logo. Acceptance: Health endpoint and config/path tests pass; clean install documented.
- [x] T02 — Hardware detection: Implement cross-platform hardware profile and resource budget, fixture tests. Acceptance: Reports available RAM, shared vs dedicated GPU, disk and OS; unknown fields explicit.
- [x] T03 — Inference and model manager: Stories260K passed real gated Windows CPU inference, streaming, cancellation, shutdown and dashboard API persistence. Managed transfer cancellation and resumption are fixture-verified. Conversational Qwen verification remains RAM-gated.
- [x] T04 — Chat and memory: SQLite migrations, conversation CRUD, streaming chat, model switch, export/delete. Restart, migration and project isolation passed with fixture inference.
- [x] T05 — Dashboard: React TypeScript UI with approved SVG, chat, hardware, models, settings and runtime status. Build, type checking and Windows Edge UI smoke passed. Future services display pending scope.
- [x] T06 — Portable launchers: Windows and Linux startup, relative paths, loopback, graceful shutdown, single-instance lock. Launcher path, shutdown and backup passed on local Windows and hosted Windows/Ubuntu.
- [ ] T07 — Bootable OS: Debian XFCE staging and a timestamped build workflow with tool, package, checksum and boot-catalog evidence are prepared. ISO build and VM boot remain pending; physical USB test separately authorized.
- [ ] T08 — Voice: Windows en-US STT/TTS verified with synthetic WAV and browser capture. Synthesized provider output is now checked for bounded mono PCM16 WAV before response/history. Local provider quality tests, physical microphones, additional locales and speaker identification remain pending.
- [ ] T09 — Tool broker: Registered providers, approval previews, scoped files, document extraction, hardware diagnostics, packaged loopback browser navigation and exact-name button interaction, native clipboard/Explorer operations and owner-approved Windows primary-display PNG capture verified. General desktop input, multi-monitor capture and broader platform acceptance remain open.
- [x] T10 — Agents and scheduler: Durable local workflow queue, role delegation, approvals, bounded retries, checkpoint/resume, schedules and reports. Restart recovery, cancellation and duplicate prevention passed.
- [x] T11 — Knowledge and research: Document indexing, cited retrieval and project isolation verified. Optional HTTPS import and embedding adapters are fixture-tested.
- [ ] T12 — Business integrations: Local invoice drafts and reports plus approved Gmail, Calendar, Mastodon scheduling and replies, HubSpot contacts and GitHub issue adapters. Mock integration and idempotency passed. Live account validation remains pending.
- [ ] T13 — Vision and creative: Bounded PNG, PCM and MP4 transforms verified with Windows FFmpeg. UTF-8/DOCX processing and native Windows en-US OCR passed. Linux FFmpeg/Tesseract, vision and generation models remain pending.
- [x] T14 — Self-extension: Declarative plugins, isolated fixture checks, verified release staging, offline activation and rollback. Permission and rollback tests passed. Staged beta launched locally on Windows.
- [ ] T15 — Release: RC17 (3,683,507 bytes; SHA-256 `a453976de229cf09f81d8b3eb5a99c5307c6838162ad1d9800af8f35b9967c5f`) matched two local Windows builds. Windows staged owner approvals, project access/discovery, assets, tools, shutdown and recovery passed. Hosted run 48373917192 passed Windows, Ubuntu and dashboard/package checks. Production acceptance remains open for live inference, desktop/process isolation, boot and platform gates.
