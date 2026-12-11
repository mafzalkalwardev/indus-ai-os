# Portable Development Toolchain (C002)

## Goal

Ship a relocatable toolchain that travels with INDUS on a 1 TB external SSD so target hosts need not preinstall Python, Git, Node, compilers, or inference engines.

## Implementation

| Module | Role |
| --- | --- |
| `backend/indus/toolchain/manifest.py` | Tool records: version, OS/arch, source, license, SHA-256 slot, install location, deps, health, compatibility |
| `backend/indus/toolchain/discover.py` | Prefer portable root, fall back to host PATH |
| `backend/indus/toolchain/verify.py` | Bounded health commands |
| `backend/indus/toolchain/paths.py` | `{INDUS_ROOT}` expansion, drive-letter rewrite, move mapping |
| `scripts/cursor/portability_harness.py` | Cross-host readiness checks |

## Policy

- **No large downloads** without owner authorization (`size_class=large` records are discovery-only until approved).
- Prefer portable equivalents over global installs.
- Preserve offline wheelhouse flow from `launchers/offline_runtime.py`.
- CUDA llama.cpp is optional and Host-B oriented; CPU runtime remains required path.

## Verification

```text
.\.venv\Scripts\python.exe -m pytest -q tests\cursor\test_toolchain.py
.\.venv\Scripts\python.exe scripts\cursor\portability_harness.py
```

Live cross-computer acceptance remains pending on authorized Host A / Host B / external SSD tests.
