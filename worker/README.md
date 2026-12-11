# INDUS Portable Worker (scaffold)

Lightweight worker runtime intended to run on authorized Windows/Linux hosts without Codex, Cursor, or the full INDUS dashboard.

## Principles

- Explicit master pairing (shared enrollment secret + worker token)
- Visible workloads (no concealed operation)
- No background service install without separate administrator approval
- Loopback/simulated mode for development
- Task-relevant context only; no vault/knowledge-base dump

## Layout

| Path | Role |
| --- | --- |
| `worker/indus_worker/__init__.py` | Package |
| `worker/indus_worker/runtime.py` | Worker runtime loop |
| `worker/indus_worker/__main__.py` | CLI entry |

## Dev usage (simulated / local)

```text
.\.venv\Scripts\python.exe -m worker.indus_worker --help
```

Production service deployment is documented in `docs/cursor/PORTABLE_WORKER_DEPLOYMENT.md` and requires explicit IT/admin authorization.
