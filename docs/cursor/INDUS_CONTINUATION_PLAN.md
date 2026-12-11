# INDUS Continuation Plan

Machine-readable companion: `knowledge/trusted/CONTINUATION_PACKAGE.json`  
Owner approval required before treating remaining goals as authorized execution.

## Purpose

Allow INDUS (local intelligence) to understand unfinished engineering after Codex/Cursor are unavailable — without auto-authorizing every task.

## Remaining high-value goals

1. **Live C020** on Host B with a real local model (not fixtures).
2. **Wire GPU offload** into ManagedEngine after Codex review.
3. **Dashboard adapters** consuming `control_adapters` payloads.
4. **Skill composition + evaluated self-improvement** for non-protected modules only.
5. **Authorized multi-host mesh** with enrollment, leases, revocation.
6. **Distributed inference backend abstraction** + authorized live benchmarks.
7. **Portable package** with offline deps and integrity manifests.
8. **Computer/browser gaps** only where Codex does not already cover.
9. **Offline multilingual STT/TTS** after owner download approval.
10. **Adversarial hardening** beyond current fixture suite.

## Dependencies

- Owner auth for Host B, downloads, mesh Ethernet, WoL.
- Codex coordination for ManagedEngine/dashboard merges.
- Local model endpoint for live acceptance.

## Approval mechanism

1. Owner authenticates.
2. Owner reviews `CONTINUATION_PACKAGE.json` goals.
3. Owner sets `approved: true` per goal (or signs an approved-goals file).
4. Startup intelligence loads only authenticated approved goals.
5. Knowledge documents remain reference-only (`grants_execution: false`).

## Source locations

| Area | Path |
|------|------|
| Integration | `backend/indus/integration/` |
| Autodev | `backend/indus/autodev/` |
| Knowledge | `backend/indus/permanent_knowledge/` |
| Mesh | `backend/indus/mesh/` |
| Worker | `worker/indus_worker/` |
| Acceptance | `benchmarks/acceptance/` |
| Mission ledger | `docs/cursor/MISSION_LEDGER.json` |
