# Order 005 acceptance matrix

The historical RC3 evidence is in [the release test matrix](TEST_MATRIX.md).

| Gate | Evidence |
| --- | --- |
| Repository | Verified `f0576b2`; PR #16 targets main, PR #17 targets its development branch. Both are drafts. |
| Managed CPU backend | Checksum rejection, authenticated startup handshake and post-launch memory rejection passed with fixtures. A real guardian process exited after its owning pipe closed. |
| Conversational inference | Pending positive measured RAM for Qwen. Order 004's Stories260K test was technical inference only. |
| Frontend | Type checking and production build passed. Managed controls use the real API. |
| Persistent goals | DAG validation, owner access, dependency order, approval, checkpoint recovery, stale result rejection and explicit evidence confirmation passed local tests. |
| Production | Remaining intelligence, isolation, boot and release gates are open. |
