# Permanent Knowledge Architecture (C003)

## Location

- Files: `knowledge/trusted/`, `knowledge/hardware/`, `knowledge/research/` (optional)
- Runtime DB: `{data}/permanent-knowledge.sqlite3` via `indus.permanent_knowledge.Store`

## Trust tiers

| Tier | Meaning | Grants execution? |
| --- | --- | --- |
| trusted | Owner charter/objectives | **No** |
| research | Imported research | **No** |
| hardware | Inventory | **No** |
| history / experience / skill / project | Supporting memory | **No** |

Imported knowledge never expands tool permissions.

## Features

- Markdown/JSON/text ingest
- SHA-256 duplicate detection
- Versioning + supersede + invalidate
- Lexical retrieval (embeddings optional / unused by default)
- Survives restart (SQLite)

## Bootstrap

`INDUS_MASTER_KNOWLEDGE.md` is imported as trusted reference-only charter under `knowledge/trusted/`.
