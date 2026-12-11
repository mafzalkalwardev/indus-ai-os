# Autonomous Engineering Engine (C002)

## Relationship to Codex developer workspaces

Codex owns `backend/indus/developer.py` (SQLite text snapshots). C002 adds a **filesystem-isolated** loop under `backend/indus/autodev/` that does not replace the dashboard developer API.

## Capabilities

| Capability | Module | Status |
| --- | --- | --- |
| Permission-bounded action set | `permissions.py` | Implemented |
| Structured plan validation | `plan.py` | Implemented |
| Repo inspect + retrieval | uses `repo_intel` | Implemented |
| Isolated workspace copy | `workspace.py` | Implemented |
| Patch apply + protected paths | `loop.py` | Implemented |
| Authorized tests only (no free shell) | `loop.py` | Implemented |
| Diagnose / retry | `loop.py` + `small_model.py` | Implemented |
| Git checkpoint + evidence | `evidence.py` | Implemented |
| Fixture vs live agents | `agents.py` | Implemented |
| Self-dev disposable drill | `selfdev.py` | Fixture verified |
| Unrestricted shell | — | **Forbidden** |

## Small-model optimization

`small_model.py` provides task decomposition, context compression, JSON schema validation, error feedback, and recommendation-based escalation using C001 `indus.recommend`.

## Security

- Model output cannot add permissions.
- Protected paths (auth, vault, broker, maintenance, launchers) blocked in self-dev.
- No network in default `PermissionSet`.
- Fixture results are labeled; live Level-1 is separate.

## Non-overlap

Does not modify `developer.py`, `goal_planner.py`, `tool_broker.py`, or ManagedEngine.
