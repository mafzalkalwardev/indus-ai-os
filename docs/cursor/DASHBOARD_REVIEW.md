# Independent Dashboard Review (C001)

**Scope:** Inspect-only prioritized improvements. No redesign while Codex owns primary UI.  
**Brand:** Preserve approved `branding/logo.svg` and existing INDUS visual identity.  
**Sources:** `frontend/src/main.tsx`, `chat.tsx`, `voice.tsx`, `goals.tsx`, `approvals.tsx`, `api.ts`, `style.css`.

## Priority P0 — Correctness / trust

1. **Unavailable capability states** — Voice locales beyond en-US, Business live adapters, Creative vision/generation, and CUDA offload should show explicit “Unavailable on this host” rather than empty success-looking panels.
2. **Hardware GPU clarity** — DXGI shared vs dedicated is shown; add copy that shared GPU memory is counted with system RAM per policy, and that CUDA offload is separate (once C001 API is wired).
3. **Auth first-run** — When owner auth is uninitialized, Overview should nudge setup (SECURITY local-trust mode) without blocking loopback health.

## Priority P1 — Task completion UX

4. **Approvals** — One-use tokens are solid; ensure expired approvals show countdown/empty state without implying replay is possible.
5. **Goals progress** — Surface blocked-by-approval vs failed validation distinctly.
6. **Chat errors** — Prefer actionable errors (budget zero, model absent, inference slot busy) over generic failures.
7. **Models** — Import/transfer busy states exist; add clearer “recommendation reason” when C001 recommend engine is integrated (size, VRAM layers, benchmark score).

## Priority P2 — Accessibility & responsive

8. **Keyboard** — Confirm all primary actions reachable; hash-nav groups are mouse-oriented — add skip link / focus order pass.
9. **Loading** — Several views use “Reading…” text; standardize `role="status"` / `aria-busy` (Hardware already partially does).
10. **Offline / runtime down** — api failures set local error strings; add a global runtime-connectivity banner.
11. **Narrow layouts** — Three nav groups + dense panels; verify Models import controls don’t overflow on 1280px.

## Priority P3 — Polish (defer redesign)

12. Navigation IA is broad (22 pages); consider progressive disclosure later, not during Order 005.
13. Inter font is established in tree — do not restyle brand chrome in C001.

## Explicit non-actions

- No complete frontend redesign.
- No logo replacement.
- No edits to Codex-touched dashboard modules in this branch unless a critical security bug appears (none requiring UI patch found).
