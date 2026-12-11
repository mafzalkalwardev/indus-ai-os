# Security Review — Continuous Mission Cursor Modules

**Label:** fixture-security-review (not a penetration test of production hosts)

## Scope

Cursor modules under `backend/indus/{integration,mesh,skills,permanent_knowledge,security_review,workflows,autodev,workforce,model_routing}` and `worker/`.

## Findings (automated suite)

Command:

```text
.\.venv\Scripts\python.exe -c "from pathlib import Path; from indus.security_review.suite import run_security_review; import json; print(json.dumps(run_security_review(Path('runtime-data/cursor-sec')), indent=2))"
```

Covered fixtures:

| Check | Expected |
|-------|----------|
| Unauthorized worker enrollment | rejected |
| Worker impersonation (bad token) | rejected |
| Malicious mesh task payload (`vault_secret`) | rejected |
| Revoked worker token replay | rejected |
| Skill permission expansion (`modify_own_permissions`) | rejected |
| Secret artifact transfer (`credential-vault.json`) | rejected |
| Research knowledge `grants_execution` | false |

## Manual / design controls

- Workflow sensitive actions require owner approval and remain draft-only by default.
- Research→trusted promotion requires `owner_approved=True`.
- Knowledge charter metadata: `grants_execution=False`, reference-only.
- Autodev bounded by `PermissionSet` and isolated workspaces.
- Portable worker `allow_persistence_service` defaults false.
- No WoL, network scan, or remote enrollment without explicit auth.
- Feature flags default off for API wire-up.

## Residual risks / blockers

- Live multi-host mesh authentication not physically verified.
- Computer-use / browser surfaces owned by Codex; Cursor must not weaken broker policy.
- Self-improvement must never touch vault, updater, recovery, or auth without owner review.

## Rule

Never weaken authentication or permission boundaries to make tests pass.
