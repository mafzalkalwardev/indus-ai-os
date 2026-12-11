# INDUS Independent Developer — Level 1 Acceptance

## Requirement

A **real local conversational model** must complete the autonomous loop on a disposable repo, repair at least one failure, commit, persist evidence, resume after restart, then repeat on a disposable INDUS-module copy. No Codex/Cursor/ChatGPT/Claude assistance during the live run.

## Harness

```text
# Fixture readiness (does NOT satisfy Level-1):
.\.venv\Scripts\python.exe -m benchmarks.se.harness.level1_acceptance

# Live acceptance on Host B after local model server is up:
.\.venv\Scripts\python.exe -m benchmarks.se.harness.level1_acceptance `
  --live --base-url http://127.0.0.1:8080 --model qwen2.5-coder-7b-instruct
```

Evidence JSON: `docs/cursor/level1-acceptance-latest.json`

## Checklist

1. Receive objective  
2. Inspect disposable repository  
3. Generate plan  
4. Modify source  
5. Run authorized tests  
6. Diagnose/repair ≥1 failure  
7. Pass independent (hidden) acceptance where applicable  
8. Verified Git commit  
9. Save evidence  
10. Resume after restart simulation  
11. Repeat on disposable INDUS module copy  

## Current status

| Item | Status |
| --- | --- |
| Harness executable | Implemented |
| Fixture verification | Required in C002 CI/tests |
| Live Level-1 on Host A (8 GB) | Blocked — conversational model RAM budget |
| Live Level-1 on Host B (RTX 4060 / 16 GB) | Pending authorized run |

Fixture-only execution **does not** satisfy this milestone.
