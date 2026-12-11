# Real Execution Path

## Target chain

Owner-approved goal → hardware detection → model selection → local inference → repository understanding → planning → code generation → isolated execution → testing → debugging → repair → verification → Git checkpoint → experience recording.

## Production entry (no Codex/Cursor IDE required)

```text
.\.venv\Scripts\python.exe scripts\cursor\independent_engineer.py diagnose
.\.venv\Scripts\python.exe scripts\cursor\independent_engineer.py models --models-dir models
.\.venv\Scripts\python.exe scripts\cursor\independent_engineer.py continuation --path knowledge\trusted\CONTINUATION_PACKAGE.json
.\.venv\Scripts\python.exe scripts\cursor\independent_engineer.py engineer --owner-auth --objective "..." --template PATH\to\disposable\repo --base-url http://127.0.0.1:8080/v1 --model MODEL_ID
```

## Component mapping

| Step | Module |
|------|--------|
| Goal / continuation | `indus.handover.continuation` (approved=false by default) |
| Hardware | `indus.hardware.probe`, `resource_budget` (2 GiB reserve) |
| Module health | `indus.integration.health` |
| Model selection | `indus.model_routing` + local `models/*.gguf` discovery |
| Inference | External local OpenAI-compatible server (llama.cpp etc.) via `OpenAICompatibleCodingAgent` |
| Repo understanding | `indus.repo_intel` inside `run_development_loop` |
| Plan / patch | Live agent JSON; **no canned plan on live** |
| Isolated exec / tests | `IsolatedWorkspace` + configured pytest command |
| Git checkpoint | `git_commit_all` |
| Experience | `ExperienceStore.record` |
| Restart recovery | `RecoveryStore` / `independent_engineer recover` |

## Explicit non-production

- `FixtureCodingAgent` and `--allow-fixture`
- SE `solution_edits.json`
- Deterministic plan fallback (fixture only)

## Host B live acceptance commands

See `HOST_B_QUICKSTART.md`.
