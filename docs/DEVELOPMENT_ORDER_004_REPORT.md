# Development Order 004

Starting checkpoint `710f4d3`. The existing private development history and the owner's untracked hardware report were preserved. Order 004 uses `codex/order-004-inference`.

## Live inference preparation

- Downloaded the official [llama.cpp b13074 Windows x64 CPU archive](https://github.com/ggml-org/llama.cpp/releases/tag/b13074), 25,641,752 bytes. Local SHA-256 matched GitHub's release digest `0517f097a8aceadc76eb1cadb30029adbfcd4ab0fc401defcdb7191f7f07208b`. The executable reported 1.1.1-dev, commit `4f4b5b261`, for Windows x86_64. The upstream runtime is MIT-licensed.
- Downloaded [Stories260K](https://huggingface.co/ggml-org/tiny-llamas/blob/def3e2dd70df35ecbf6403ea347de4c5977220c1/stories260K.gguf), 1,185,376 bytes. SHA-256 matched publisher LFS metadata `047bf46455a544931cff6fef14d7910154c56afbc23ab1c5e56a72e69912c04b`. Its model card does not specify a weights license. Keep it local for technical verification. Registered it in the ignored model manifest.
- The [official Qwen Q4_K_M file](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf) is Apache-2.0, 491,400,032 bytes, SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`. Download and conversational testing remain pending the measured budget. The Qwen ChatML path is fixture-tested.
- The smoke preflight observed 2,171,863,040 bytes available. The reserve left 24,379,392 bytes, below the 269,751,904-byte Stories estimate. No model server or real inference ran. Startup, time to first token and throughput are unmeasured. T03 remains open.

Run `./scripts/verify_live_inference.ps1` from a regular PowerShell with Codex and any unneeded applications closed. It uses the pinned files under `runtime-data/order-004`, applies the unchanged policy before and after startup, and uses a temporary chat database. It checks real generation, cancellation, backend failure and persistence if the preflight passes. The dashboard check calls its actual ASGI API and does not launch a browser. An explicit `-Qwen` run can fetch the pinned Qwen file with byte progress after measured budget reaches its 764,029,792-byte estimate. The latest hardware-only recheck still had a budget of 171,384,832 bytes.

## Independent implementation

- Added registered-model metadata, offline SHA-256 registration, dashboard memory fit and an explicit backend identity check. Existing ordered fallback uses the same reserve. Managed general-purpose start/stop, download progress and live monitoring are pending.
- `.venv/Scripts/python -m pytest -q tests/test_inference.py tests/test_chat.py`: 22 passed. `npm run typecheck` and `npm run build` passed.
- T03 remains the next live gate after the owner can restore clean available memory.

## Owner security

- Added offline owner initialization, scrypt password verification with retry throttling, expiring memory-only sessions, dashboard sign-in, logout and API enforcement. Existing homes opt in explicitly.
- Added an offline AES-256-GCM integration vault with a separate scrypt passphrase. Credentials are decrypted only during authorized local startup. No real owner credential was requested or stored during tests.
- X64 Windows installed the pinned cryptography, cffi and pycparser dependencies. Browser and API fixture verification use isolated homes. Direct access by a process with the owner's OS privileges is outside the application boundary.
- `INDUS_TEST_OWNER_AUTH=1 npm run smoke` passed in Edge, including authorized conversation export, reload and logout. Vault tests rejected a wrong passphrase and tampered ciphertext. `pip check` and pip-audit against the pinned runtime passed. Checkpoint `81fa232` passed hosted Windows, Ubuntu and dashboard/package CI.

## Planning and remaining verification

- The Agents screen accepts a goal from a signed-in owner and asks the local model for one registered read-only report recipe. Extra fields, unknown recipes and arbitrary command requests cannot create a job. The existing queue persists the validated proposal and waits for manual approval. Chat and the planner share a single inference slot.
- A fixture returned an invalid action first, then a valid memory report. API and runtime tests verified scope, explicit approval and persistent execution output. The live model planner remains unverified. The scheduler now uses the claim timestamp for newly due jobs, fixing a regression exposed when the clock ticked between scheduling and claiming.
- General model process lifecycle controls, continuous monitoring, real dashboard model output and live planning remain pending. The workspace has no configured owner credentials and the real assistant is awaiting live inference.
- Final local `python -m pytest -q`: 63 passed, 5 optional/platform skips. `pip check`, dashboard type check/build and authenticated Edge smoke passed.
