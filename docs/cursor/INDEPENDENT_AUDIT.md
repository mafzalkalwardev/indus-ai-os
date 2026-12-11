# INDUS AI OS — Independent Engineering Audit (C001)

**Auditor role:** Cursor independent engineer (security, GPU, QA)  
**Workspace:** `D:\INDUS\indus-cursor`  
**Branch:** `cursor/independent-engineering`  
**Base checkpoint (verified):** `3bc9f344a9f8e0bfe0b49e884a91d996e0a236ed` — *Record Debian staging path verification*  
**Upstream tip at audit start:** `origin/codex/order-005-intelligence` @ `3bc9f34`  
**Codex workspace (untouched):** `D:\INDUS\indus-ai-os` / PR #19  
**Audit date:** 2026-03-11  

**Evidence classes used below**

| Tag | Meaning |
| --- | --- |
| **Claimed** | Stated in docs/CURRENT_STATE or order reports |
| **Code** | Present in this checkout |
| **Fixture** | Covered by automated tests (not live hardware/model) |
| **Live** | Documented real execution on a host |
| **Missing** | Not implemented or not verified |

---

## 1. Project snapshot

INDUS is a portable loopback FastAPI + React dashboard + SQLite runtime with managed llama.cpp GGUF inference, opt-in owner auth, tool broker, goals/agents, knowledge, media, and Debian live-build staging. Package version: `0.1.0rc27`. Docs for MASTER_PLAN / ARCHITECTURE / SECURITY / ROADMAP live under `docs/` (not repo root), except `AGENTS.md`.

### Capability matrix (verified against checkout + docs)

| Area | Status | Evidence class |
| --- | --- | --- |
| Foundation / health / packaging RC27 | Complete (unpublished) | Claimed + Code |
| Hardware probe (RAM/DXGI/DRM) | Complete | Code + Fixture; Live Windows historically |
| Managed CPU inference | Fixture-complete; Stories260K live; Qwen gated | Fixture + Live (Stories260K) |
| Chat / memory / SSE | Complete | Code + Fixture |
| Dashboard SPA | Complete (functional; UX gaps) | Code |
| Owner auth + vault | Opt-in complete | Code + Fixture |
| Tool broker / approvals | Defaults-off; one-use tokens | Code + Fixture; live UIA partial |
| Goals / planner / roles | Fixture-complete | Fixture |
| Knowledge / research | Fixture-complete | Fixture |
| Voice (Windows SAPI) | en-US only | Fixture + Live en-US; Missing multilingual |
| Bootable Debian | Staging + path confinement | Code + Fixture; Missing ISO/boot |
| NVIDIA CUDA offload | Missing in tree | Missing → C001 module |
| Model benchmarks | Missing in tree | Missing → C001 `benchmarks/` |
| Hardware-aware recommend beyond “first fit” | Partial | Code (dashboard suggested flag) |
| Multilingual offline STT/TTS | Missing | Missing → evaluation only |

---

## 2. Architecture notes (no rewrite)

Existing layout flattens intended packages (`core/`, `agents/`, `benchmarks/`, …) into `backend/indus/`. C001 adds **side modules** only:

- `backend/indus/gpu/` — NVIDIA discovery & offload planning (not wired into ManagedEngine)
- `benchmarks/` — independent benchmark runner + tasks
- `backend/indus/recommend/` — model recommendation from hardware + results
- `docs/cursor/`, `tests/cursor/`

Do not merge GPU offload into `inference/managed.py` until Codex reviews integration.

---

## 3. Security and quality findings

Severity: **Critical** / **High** / **Medium** / **Low** / **Info**.  
Overlaps with active Codex work are marked **COORDINATE** (document only; do not patch core modules here).

### S1 — Owner auth optional (local OS-user trust) — Medium

**Source:** `backend/indus/owner_access.py` `OwnerAccess.permits()` — when `not self.enabled and self.setup_digest is None`, all routes are permitted.  
**Risk:** On a shared Windows session, any local process/browser can call the API without a passphrase. Documented in `docs/SECURITY.md` as intentional.  
**Repro (fixture):** Start home without `owner-auth.json`; `GET /api/models` succeeds without `Authorization`.  
**Proposed fix (COORDINATE):** First-run dashboard nudge + optional “require owner auth” config default for new homes; do not silently change existing homes.  
**C001 action:** Fixture in `tests/cursor/test_security_audit.py`.

### S2 — Single in-memory session; restart clears auth — Info / Low

**Source:** `OwnerAccess.login` stores one `self.digest`; process restart clears it.  
**Risk:** Expected for loopback; concurrent browser tabs share one session token replacement.  
**Proposed fix:** Document multi-tab behavior; optional multi-session map later.

### S3 — Approval tokens are one-use (replay resisted) — Positive

**Source:** `ToolBroker.take()` deletes pending token before execute.  
**Verification:** Fixture asserts second execute with same token fails.  
**Residual:** `pending` dict mutations are not under an asyncio lock; concurrent prepare/execute could race (**Medium**, **COORDINATE** with `tool_broker.py`).

### S4 — Path traversal / symlink / junction confinement — Mostly strong

**Source:** `tool_providers.checked_path`, model import in `main.py`, Debian `prepare_live` path checks (Codex Dec 11).  
**Positive:** Relative component regex, reparse-point rejection, resolve containment.  
**Residual:** Native symlink creation still WinError 1314 on some hosts — symlink behavior partially unverified (**Info**). Parent-symlink staging bug fixed in Codex tip (**Claimed** hosted pending historically; tip records verification).

### S5 — Prompt injection into planner / chat notes — Mitigated, residual Medium

**Source:** `goal_planner.py` untrusted memory labels; `chat.py` JSON note wrapping; strict capability validator.  
**Risk:** Residual instruction-following by live models; fixtures reject unauthorized capabilities.  
**Proposed fix:** Keep validator as authority; expand adversarial fixture corpus in C001 benchmarks (instruction-following / tool-selection tasks). **COORDINATE** before changing planner prompts.

### S6 — Unsafe model-generated actions — High (accepted open gate)

**Source:** AppContainer harness is fixed-fixture only; model-generated patches disabled (`docs/CURRENT_STATE.md`).  
**Risk:** Enabling generated code execution without sandbox is High.  
**C001 action:** Do not enable; document in integration guide.

### S7 — Subprocess execution — Medium residual

**Source:** PowerShell for voice/desktop/capture; `run_python` with `-I`; managed llama.cpp child.  
**Positive:** Encoded constant scripts; owner data on stdin; timeouts; CREATE_NO_WINDOW.  
**Residual:** Same-user process compromise; AppContainer not default for tools.

### S8 — Credential leakage — Low residual

**Source:** Vault AES-GCM; audit redaction of text payloads for desktop.set_text; notes pattern checks.  
**Residual:** Plaintext SQLite conversations; Python memory zeroize not guaranteed (documented).

### S9 — Memory / storage exhaustion — Partially mitigated

**Source:** 2 GiB host reserve; 16 GiB import cap; 10 GiB free reserve; WAV/tool byte bounds.  
**Residual:** Managed memory double-count on Windows acknowledged; no peak-generation credit (**COORDINATE**). GPU VRAM not in budget today (**C001 GPU module**).

### S10 — Misleading dashboard capability presentation — Medium (UX/security)

**Source:** Frontend pages for Voice/Business/Creative Studio exist while multilingual voice, live integrations, and vision models are unavailable.  
**Risk:** Owners may believe unavailable capabilities work.  
**Proposed fix:** Explicit unavailable-state copy (dashboard review Phase 7). **COORDINATE** with Codex UI edits.

### S11 — Host/Origin boundary — Positive

**Source:** `main.py` `local_owner_boundary` middleware restricts Host and foreign Origin / Sec-Fetch-Site.

### S12 — Missing automated coverage for C001 surfaces — High (gap)

No GPU CUDA, benchmark, or recommendation suites existed at base. C001 adds `tests/cursor/`.

---

## 4. Overlap with Codex Order 005 (do not touch)

| Module | Reason |
| --- | --- |
| `inference/managed.py` | Active managed lifecycle / memory accounting |
| `os/debian/prepare_live.py` | Just patched path confinement |
| Dashboard `main.tsx` / chat / goals | Active UI |
| PR #19 / `codex/order-005-intelligence` | Codex ownership |

Documented fixes for those areas belong in coordinated integration, not this branch’s core edits.

---

## 5. Resource / environment notes (this host)

- Python 3.12.10 available; local `.venv` used for C001 tests.
- D: free space ~30+ GiB at audit start (above 10 GiB project floor).
- Available RAM historically near/below Qwen budget with 2 GiB reserve — no model downloads.
- NVIDIA CUDA live verification: **not claimed** on this development host unless `nvidia-smi` succeeds (see GPU_INTEGRATION.md).

---

## 6. Phase completion plan (C001)

1. This audit document  
2. Security fixture suite under `tests/cursor/`  
3. Isolated NVIDIA GPU provider + fixtures  
4. Benchmark framework under `benchmarks/`  
5. Recommendation engine  
6. Voice evaluation report (no large model downloads)  
7. Dashboard improvement report  
8. Integration guide + draft PR → `codex/order-005-intelligence`

Updates continue in `docs/cursor/C001_REPORT.md`.
