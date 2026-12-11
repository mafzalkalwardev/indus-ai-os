# Independent Engineering Entrypoint Audit

## Entrypoint

`scripts/cursor/independent_engineer.py` + SSD `deploy/ssd/launchers/indus-engineer.cmd`

## Integration status

| Subsystem | Integration |
|-----------|-------------|
| Local inference | OpenAI-compatible `base_url` → `OpenAICompatibleCodingAgent` (llama-server) |
| Permission broker | `PermissionSet` in autodev loop; production forbids fixture; `INDUS_PRODUCTION=1` |
| Persistent goals | Continuation package + optional approval sidecar; trusted file stays unapproved |
| Recovery | `RecoveryStore` + shutdown launcher marks interrupted |
| Hardware admission | `resource_budget` 2 GiB reserve; diagnose blockers |
| FastAPI `indus serve` | **Not mounted** — CLI is the independent path without Codex dashboard |
| Owner vault | Not bypassed; mesh tasks still forbid vault payloads |

## Simulated intelligence guards

- Engineer refuses missing `--base-url` unless `--allow-fixture`
- `--require-live` / `INDUS_PRODUCTION` reject fixtures
- Live plan schema failure does **not** fall back to canned plan
- `production_fixture_forbidden` / `assert_live_agent` in pipeline

## Gaps remaining

- Full permission broker / goals API from Codex FastAPI still separate
- Live path needs Host B artifacts + running server
