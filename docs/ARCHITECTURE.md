# Architecture

The built React dashboard runs on the FastAPI loopback origin. Hardware, model inventory, runtime configuration and the conversation API supply its live data. Node is a build dependency only. The owner-local SQLite database is scoped by project slug and created under the resolved runtime storage root.
UI (React/TypeScript, optional Tauri later) -> loopback FastAPI -> orchestrator -> model adapter / policy-enforced tool broker -> platform adapters. SQLite stores persistent state; model files and documents outside Git. Use REST for commands and SSE for streaming. Separate scheduler worker with durable queue; one active writer per drive. Runtime paths derived from launcher location or explicit INDUS_HOME. Use atomic config writes and schema migrations.

## Interfaces
ModelAdapter: probe(), list_models(), stream(messages, options), cancel(), health(). HardwareProfile: OS, arch, CPU flags, available_ram_bytes, dedicated_vram_bytes, shared_gpu, storage_free_bytes, backend capabilities. ToolBroker: validate schema, authorize project scope, execute with timeout, redact and audit. TaskRunner: claim, checkpoint, retry, cancel, complete; idempotency keys for external side effects. PluginManifest: id, version, entrypoint, platforms, permissions, dependencies, checksum. Never load arbitrary plugin code into trusted supervisor.

## Data model
users, conversations, messages, memories, projects, agents, tasks, task_checkpoints, workflows, schedules, models, plugins, tools, permissions, approvals, knowledge_sources, documents, audit_logs, updates, backups. Use foreign keys, migrations, UTC timestamps, project scopes, retention and export. Credentials separate encrypted vault. SQLite on local mounted drive only; no concurrent multi-host access.

## Model selection

The local planner shares the dashboard chat inference slot. It validates a model-proposed recipe against the registered read-only reports, and passes only that recipe to the existing durable approval queue. The worker runs the recipe's registered steps after owner approval. The planner has no shell or external-account capabilities.
Read config/model-policy.json; actual available RAM and verified backend support override nominal hardware tiers. Estimate weight bytes plus KV cache, runtime and tool overhead. Do not double-count shared GPU RAM. Probe candidate with bounded test; fallback on OOM or failure; never download without explicit approval. Keep model choice independent from memory. Development routing separate from runtime selection.

## Layout to implement
backend/indus/{core,inference,hardware,memory,agents,tools,voice,vision,scheduler,security,plugins}; frontend/; launchers/{windows,linux}; os/{debian,boot,installer}; tests/; benchmarks/; scripts/; docs/. Build only as needed; avoid empty scaffolding masquerading as functionality.
