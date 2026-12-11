# Independent Handover

## What INDUS must be able to retrieve

| Topic | Source |
|-------|--------|
| Identity | `knowledge/trusted/INDUS_MASTER_KNOWLEDGE.md` |
| Objectives / unfinished goals | `CONTINUATION_PACKAGE.json` + ledger |
| Architecture | `REAL_EXECUTION_PATH.md`, integration docs |
| Status | `CAPABILITY_INVENTORY.json`, audit |
| Tools | `available_tools` in continuation package |
| Security boundaries | package `security_boundaries` + vault rules |
| Hardware limits | package + host profiles |
| Experiences | `ExperienceStore` after pipeline runs |

## Ingestion

```text
load_continuation_package(path, expected_sha256=..., owner_authorized=...)
```

- Validates required keys, JSON, integrity hash
- Rejects `grants_execution=true`
- Keeps goals non-runnable until owner authorization
- Pipeline stores package text as trusted **reference** metadata with `grants_execution: false`

## Approval remains disabled

`approved: false` in repo. Owner must consciously authorize.

## Restart recovery

```text
independent_engineer.py recover --mark-interrupted --reason power_loss
independent_engineer.py recover --session-id pipeline-1 --store runtime-data\...\recovery.json
```
