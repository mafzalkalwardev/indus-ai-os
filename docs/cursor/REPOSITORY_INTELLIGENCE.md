# Repository Intelligence (C002)

## Module

`backend/indus/repo_intel/`

- Directory-tree indexing with size/file caps
- Language + role classification (source/test/config/docs)
- Python AST symbol extraction; JS/TS regex fallback
- Import listing
- Incremental re-index of changed paths
- Query retrieval with context-window budgeting
- Exclusions: venvs, node_modules, runtime-data, secrets, GGUF/weights, `.env*`

## Design for small models

Retrieve a few high-overlap fragments instead of whole repositories. Compress with `autodev.small_model.compress_context`.

## Non-overlap

Does not replace knowledge FTS (`knowledge.py`). Code index is for development retrieval only.
