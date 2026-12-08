# Roadmap
Dependencies are sequential by default; document exceptions.

- [x] T01 — Foundation: Create Python package, minimal FastAPI health endpoint, config loader, path resolution, pytest and CI; preserve logo. Acceptance: Health endpoint and config/path tests pass; clean install documented.
- [x] T02 — Hardware detection: Implement cross-platform hardware profile and resource budget, fixture tests. Acceptance: Reports available RAM, shared vs dedicated GPU, disk and OS; unknown fields explicit.
- [ ] T03 — Inference and model manager: Implement llama.cpp server adapter, model manifest, resource estimates, fallback, cancellation; mock tests then approved real model smoke test. Acceptance: Mock tests pass; real inference only marked verified with actual output. Status: implementation and mock tests complete; real-model smoke pending.
- [x] T04 — Chat and memory: SQLite migrations, conversation CRUD, streaming chat, model switch, export/delete. Restart, migration and project isolation passed with fixture inference.
- [x] T05 — Dashboard: React TypeScript UI with approved SVG, chat, hardware, models, settings and runtime status. Build, type checking and Windows Edge UI smoke passed. Future services display pending scope.
- [ ] T06 — Portable launchers: Windows and Linux startup, relative paths, loopback, graceful shutdown, single-instance lock. Windows launcher, path, shutdown and backup passed. Hosted Linux check pending.
- [ ] T07 — Bootable OS: Debian XFCE integration, GRUB/UEFI, recovery and installation guide; build image in isolated authorized environment. Acceptance: VM boot test; physical USB test separately authorized; no host disk writes.
- [ ] T08 — Voice: Push-to-talk STT/TTS, language selection, cancellation, then wake word and speaker recognition optional. Acceptance: Audio fixtures and actual language quality tests; unsupported languages reported.
- [ ] T09 — Tool broker: Scoped files, terminal sandbox, browser and desktop adapters, permissions, audit, emergency stop. Acceptance: Denied paths/actions and timeout tests; no unauthorized external side effects.
- [ ] T10 — Agents and scheduler: Durable task queue, project roles, bounded retries, checkpoint/resume, reports. Acceptance: Restart recovery, cancellation and duplicate prevention tests.
- [ ] T11 — Knowledge and research: Document indexing, retrieval provenance, web research adapter, project isolation. Acceptance: Source citations and cross-project isolation tests.
- [ ] T12 — Business integrations: Authorized social publishing/comments, email, project APIs, invoices and analytics. Acceptance: Mock integration and idempotency tests; live actions separately authorized.
- [ ] T13 — Vision and creative: Opt-in screenshot/OCR, multimodal adapter, FFmpeg, document and optional image tools. Acceptance: Fixture tests and hardware capability checks.
- [ ] T14 — Self-extension: Plugin manifests, isolated build/test, staged activation, rollback, immutable recovery. Acceptance: Failed update rollback and permission escalation rejection tests.
- [ ] T15 — Release: Cross-platform benchmarks, security review, backup/restore, docs, packaging, checksums. Acceptance: Acceptance matrix with real evidence and explicit unresolved failures.
