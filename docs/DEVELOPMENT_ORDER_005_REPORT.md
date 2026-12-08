# Development Order 005

## Reconciliation and managed inference

- Created `codex/order-005-intelligence` from synchronized `f0576b2`. Draft PR #16 targets main, and draft PR #17 targets PR #16's head branch. The owner's diagnostic file was preserved and ignored.
- Windows measured 1,627,402,240 bytes available RAM, zero inference budget and 33,508,343,808 bytes free on the project volume. Qwen was not downloaded.
- Managed inference adds owner-only start and stop, pinned executable and model hashes, dynamic loopback binding, ephemeral authentication, identity verification, dashboard status polling and an owned-child pipe guardian. Register a conversational model, initialize owner access, and add an ignored `config/model-runtime.json` containing `executable`, `sha256` and optionally `threads`. The executable must be under the configured runtime storage. The supported flags match the Order 004 llama.cpp CPU build.
- The pre- and post-start checks retain the full estimate above the 2 GiB reserve. The post-start check can conservatively count already-resident memory in the estimate. The Order 004 working-set sample is insufficient evidence to credit it back, since resident pages and future peak allocations differ. No credit was introduced.
- Targeted inference, chat and planner tests passed (27), along with the frontend type check and build. Managed startup was fixture-tested. The guardian exercised a real disposable process. Live managed Qwen, general runtime compatibility and resumable transfers remain pending.
- Next independent task is persistent owner goal state and restart recovery.
