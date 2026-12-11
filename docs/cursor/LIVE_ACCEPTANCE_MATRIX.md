# Live Acceptance Matrix — C020

Harness: `python -m benchmarks.acceptance.full_harness`  
Live: `python -m benchmarks.acceptance.full_harness --live --base-url URL --model NAME`

| # | Requirement | Fixture | Live Host A | Live Host B |
|---|-------------|---------|-------------|-------------|
| 1 | Launch without Codex/Cursor | FIXTURE_VERIFIED (modules) | BLOCKED (needs packaged deploy) | NOT STARTED |
| 2 | Detect hardware | FIXTURE_VERIFIED | LIVE (probe) | NOT STARTED |
| 3 | Select compatible local model | UNIT (router) | BLOCKED (RAM reserve) | NOT STARTED |
| 4 | Load permanent knowledge | FIXTURE_VERIFIED | FIXTURE_VERIFIED | NOT STARTED |
| 5 | Restore approved goals | FIXTURE_VERIFIED | FIXTURE_VERIFIED | NOT STARTED |
| 6 | Understand disposable repo | FIXTURE_VERIFIED (SE) | NOT STARTED | NOT STARTED |
| 7 | Generate implementation plan | FIXTURE agent | BLOCKED (model) | NOT STARTED |
| 8 | Write code with real local model | FixtureCodingAgent only | BLOCKED | NOT STARTED |
| 9 | Isolated tests | FIXTURE_VERIFIED | BLOCKED | NOT STARTED |
| 10 | Diagnose/repair failure | fail_once fixture | BLOCKED | NOT STARTED |
| 11 | Pass acceptance tests | FIXTURE core steps | BLOCKED | NOT STARTED |
| 12 | Git checkpoint | FIXTURE_VERIFIED | BLOCKED | NOT STARTED |
| 13 | Record experience | FIXTURE_VERIFIED | BLOCKED | NOT STARTED |
| 14 | Resume after restart | SessionStore | BLOCKED | NOT STARTED |
| 15 | Self-dev INDUS module copy | FIXTURE_VERIFIED | BLOCKED | NOT STARTED |
| 16 | Stage candidate self-update | IMPLEMENTED (docs only) | — | — |
| 17 | Request owner approval | IMPLEMENTED (manual) | — | — |
| 18 | Verify rollback docs | IMPLEMENTED | — | — |
| 19 | Migrate to another computer | NOT STARTED | — | HOST_B_DEPLOYMENT |
| 20 | Resume same goal | SCAFFOLDED | — | NOT STARTED |

**Distributed acceptance:** BLOCKED pending authorized multi-host mesh.

**Honesty rule:** Fixture success ≠ complete independent deployment acceptance.
