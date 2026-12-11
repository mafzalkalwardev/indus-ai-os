# Continuous Mission 001 — Engineering Decisions

**Trust:** trusted reference knowledge. `grants_execution: false`.

## Decisions

1. Continuous work branches from C003 tip (`e9e3a43`), not Codex tip, preserving PR chain.
2. Cursor modules stay side-by-side; Codex-owned ManagedEngine/dashboard are not mutated without coordination.
3. Integration uses contracts + health checks + default-off feature flags.
4. Fixture agents prove wiring; live model proof requires Host B (or sufficient RAM) and local endpoint.
5. Research knowledge promotes only with explicit owner approval and never grants execution.
6. Workflows separate draft from external side effects; sensitive actions deny without approval.
7. Mesh defaults to simulated / local process pool; no network recruitment.
8. Voice/vision plans list candidates but forbid automatic large downloads.
9. Control center exposes adapter JSON panels; live vs demo flagged explicitly.
10. Continuation package is machine-readable but `approved: false` until owner authorizes.

## Known failures / limits

- Host A live conversational inference blocked by RAM reserve policy.
- Distributed inference not LIVE VERIFIED; research only.
- Skill self-improvement of protected components explicitly forbidden.
