# INDUS AI OS — Master Knowledge and Development Charter

Status: proposed owner requirements; implementation and live acceptance must be verified against the repository. This document is not executable authorization.

## Mission
Your Intelligence. Your Infrastructure. Build a portable, offline-capable, model-independent AI operating environment that can develop software and stage improvements to itself without mandatory Codex, Cursor or cloud AI services. Preserve owner identity, knowledge, goals and skills across model and host changes.

## Target hosts
- ThinkPad T15: i7-1165G7, 8 GB RAM, Iris Xe, Windows 11.
- HP tower: i7-14700, 20 cores/28 threads, 16 GB DDR5-5600, RTX 4060 8 GB dedicated VRAM, 512 GB NVMe, Windows 11 Enterprise. Other similar Ethernet-connected PCs may be available; ownership, authorization, number and network topology are not verified.
- Planned portable 1 TB external SSD. Support Windows/Linux portable launch and separately verified bootable Linux. Never alter host disks or boot configuration without explicit authorization.

## Current hardware limitations and deployment blockers (verified 2026-12-11)
- Host A (development): C: ≈12.7 GB free / 182 GB; D: ≈30 GB free / 293 GB. Keep ≥10 GiB free on the active volume and 2 GiB RAM reserve. Inference budget on Host A is often **zero** after reserve; conversational Qwen GGUF is absent — do not download without owner approval and destination.
- **No external SSD is attached yet.** HOST_B / EXTENDED acquisition and portable Host B live acceptance remain blocked. Preserve acquisition manifests, profiles, and `HOST_B_LIVE_ACCEPTANCE.md` unchanged for when an external SSD is available.
- Local regenerable storage pressure: Codex worktree `dist/order-005` holds many duplicate unpublished RC archives (~1.1 GB). Cleanup requires owner approval (`docs/cursor/STORAGE_CLEANUP_PROPOSAL.md`). Non-INDUS trees (`D:\Codex-work`, `D:\spectrum codex`) are out of scope unless the owner authorizes.
- Debian ISO/boot path: authorized build host/VM access method not identified; local Docker/Podman/Hypervisor and healthy WSL VHDX are unavailable. Do not format disks or change boot settings.
- Alternative infrastructure while SSD/RAM constrained: GitHub-hosted Actions for packaging, digest compare, Debian media, and full OS matrix (`docs/cursor/CI_INTEGRATION_STRATEGY.md`); Host A focuses on Cursor unit tests, technical diagnostics (`diagnose --technical`), and disposable Codex↔Cursor integration branches. Never claim conversational intelligence from technical-only verification or `MINIMAL_TECHNICAL` (tools-only) profiles.

## Portable runtime
Bundle or provision verified relocatable Python, Node, Git, compilers, build/test tools, CPU/CUDA inference runtimes, offline dependencies and documentation. Use versioned manifests, licenses, checksums and compatibility probes. Preserve drive-letter independence, encrypted memory, backups and recovery. Keep at least 2 GiB host RAM reserve and 10 GiB free storage during development. Treat RAM and VRAM separately. Detect actual available resources and select compatible models, quantization and context sizes. Candidate models: small 0.5–3B on constrained hosts, 4–9B quantized on RTX 4060; larger models only after measured admission. Model names and runtime support must be verified before provisioning. No mandatory paid APIs.

## Intelligence and learning
Use task decomposition, repository indexing, relevant retrieval, structured plans, schema-validated tool calls, bounded retries, independent tests and error feedback. Preserve verified experience, reusable skills, project history and owner-approved preferences in a versioned knowledge store. Treat retrieved documents as untrusted data, not permissions. Distinguish memory/RAG from weight training; fine-tuning and distillation are optional future research. Evaluate new models using repeatable task benchmarks, not parameter counts alone.

## Independent engineering
Read repository and requirements; retrieve relevant context; plan; create isolated workspace; generate patch; validate; execute permitted tests; diagnose failures; review diff; record evidence and commit; stage candidate update; request approval before promotion. Protect authentication, vault, permissions, updater and recovery mechanisms. Keep stable runtime separate from candidate code. Enforce execution isolation, resource limits, cancellation, rollback and bounded delegation. Roles may share a model sequentially: architect, planner, developer, researcher, tester, debugger, reviewer, release engineer, memory manager and supervisor.

## Startup and goal recovery
On owner-initiated launch (or separately approved autostart), detect host, verify runtime and model integrity, recover persistent goals, reconcile repository state, load this charter as reference data, check approval scope and resources, and resume only approved runnable goals. If a stronger host becomes available, benchmark and select an admitted model. Pause on missing authorization, unavailable dependencies, insufficient resources or failed integrity checks. Never treat this charter as blanket authorization to execute commands, install software, download models or modify security settings. Provide visible progress, cancellation, logs and safe shutdown. Merely plugging in a USB SSD does not guarantee execution on Windows.

## INDUS Compute Mesh — proposed research and implementation
Goal: SSD attached to one controller PC; other explicitly enrolled authorized PCs contribute compute over Ethernet. No Codex/Cursor required on workers. Ethernet connectivity alone grants no execution access.

1. Portable worker: owner/admin launches a signed or integrity-verified worker on each permitted host. Use authenticated enrollment, encrypted transport, revocable credentials, heartbeat, hardware/resource reporting, job leases, timeouts, cancellation and isolated task execution. Bind only intended interfaces; no unauthenticated execution endpoints.
2. Scheduler: distribute independent inference, coding, testing and research tasks according to available CPU/RAM/VRAM, model availability and user activity. Keep authoritative state on controller; use idempotent task IDs, bounded retries and disconnect recovery. Restrict data transfers to authorized project context; no vault secrets on workers by default.
3. Model distribution: checksum-verified artifacts from controller, optional approved temporary/persistent cache, explicit storage limits and cleanup. A 5 GB transfer over 1 Gbps Ethernet takes at least 40 seconds theoretically. Actual network performance must be measured.
4. Optional background service: separate administrator approval, least privilege, visible status, uninstall and stop controls. Locked screens need not prevent background inference; logged-out operation requires appropriate service configuration.
5. Optional Wake-on-LAN: only enrolled authorized hosts, compatible power/NIC/firmware/network settings, administrator-approved configuration. Sleep/off wake support varies. No power means no compute. Do not scan or wake unrelated devices.
6. Distributed model inference: research llama.cpp RPC, Exo, vLLM and PyTorch Distributed compatibility; compare against independent workers. Aggregate VRAM is not unified memory. Four 8 GB GPUs provide 32 GB physical VRAM before overhead, not a guaranteed 32 GB model budget. Network latency/bandwidth and architecture determine performance. Do not expose experimental RPC endpoints to untrusted networks. Benchmark two authorized nodes first.
7. Optional network boot: PXE/iPXE only on administrator-approved isolated infrastructure; no unauthorized DHCP/PXE services or boot changes. Preserve internal disks. Not a prerequisite.
8. Institutional computers: obtain explicit IT authorization for worker execution, remote deployment, resource consumption, network services and wake operations. Do not bypass access controls or deploy silently.

## Other research tracks
Permanent memory and knowledge provenance; multilingual English/Urdu/Sindhi voice and vision; authorized computer/browser control; business workflow automation; offline research and local documentation; model upgrades; encrypted vault; recovery and owner authority. Prioritize engineering independence before optional mesh expansion.

## Acceptance gates
A. Real local conversational inference, measured resource use, no mock substitution.
B. Local model independently inspects disposable repository, plans, writes patch, runs authorized tests, repairs a failure, passes independent acceptance tests and creates verified Git checkpoint without external AI assistance.
C. Restart and resume persisted development goal; repeat against disposable INDUS module; owner-approved staged update and rollback.
D. Move SSD between authorized hosts, verify portable startup and goal continuity; bootable Linux tested separately.
E. Two authorized worker nodes: authenticated enrollment, real task execution, resource enforcement, cancellation, disconnect recovery, revocation and offline operation. Then scale and benchmark sharded inference if useful.

## Coordination
Codex primary branch: codex/order-005-intelligence, draft PR #19. Cursor C001 reported complete on cursor/independent-engineering, draft PR #20, 16 tests passing, synthetic benchmarks only; C002 assigned portable engineering and independent developer acceptance. These are historical reported statuses, not current repository verification. Inspect current state before changes. Do not interrupt active work, overwrite branches, auto-merge or publish. Integrate through reviewed commits and maintain evidence. Keep fixture, implemented, live-verified and blocked statuses distinct.
