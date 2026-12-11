# Deployment Inventory

| Artifact | Status | Notes |
|----------|--------|-------|
| INDUS app source (Cursor modules + handover) | **INCLUDED** | Copy to `SSD/app` |
| Mission docs / continuation package | **INCLUDED** (`approved=false`) | |
| SSD launchers | **INCLUDED** | `deploy/ssd/launchers` |
| Artifact manifest | **INCLUDED** | checksums null until download |
| Acquisition / approve / mesh verify scripts | **INCLUDED** | no auto-download |
| Portable CPython 3.12 | **MISSING — REQUIRED DOWNLOAD** | |
| Wheelhouse + app venv | **MISSING — REQUIRED BUILD** | `offline_runtime.py prepare` |
| Portable Git | **MISSING — REQUIRED DOWNLOAD** | |
| llama.cpp CUDA server | **MISSING — REQUIRED DOWNLOAD** | RTX 4060 |
| llama.cpp CPU server | **MISSING — REQUIRED DOWNLOAD** | fallback |
| Qwen2.5-7B Q4 coding GGUF | **MISSING — REQUIRED DOWNLOAD (approval)** | |
| Qwen2.5-3B Q4 chat GGUF | **MISSING — REQUIRED DOWNLOAD (approval)** | |
| Node.js portable | **OPTIONAL** | dashboard only |
| MSVC Build Tools | **HOST OPTIONAL** | prefer wheels |
| Live Host B verification | **BLOCKED** | needs owner + artifacts |
| Multi-host mesh | **BLOCKED** | authorization |

## Live verification blockers

1. Owner must approve downloads and fill sha256 in manifest  
2. Host B physical access  
3. Local llama-server must serve chosen model  
4. Continuation remains unapproved until sidecar authorization  
