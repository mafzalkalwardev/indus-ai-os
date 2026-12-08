# Master specification

The portable beta is the current development delivery. Use the [release acceptance matrix](TEST_MATRIX.md) for verified behavior and pending gates. The beta package stays separate from the bootable operating system, model weights and account credentials.
## Mission
One portable, owner-controlled AI ecosystem, running natively from external USB Debian XFCE or as a Windows/Linux portable application. Same models, project data, memory and branding across modes. No mandatory subscription or cloud connection. User controls model choice, instructions, tools and automation permissions; model capability, laws, platform rules and hardware remain constraints.
## Functional scope
- Hardware discovery: CPU architecture/features, available RAM, dedicated versus shared GPU memory, drivers, storage, network, audio, camera; adaptive concurrency and context size.
- Model manager: GGUF import, verified download, checksums, license metadata, compatibility checks, benchmark, selection, fallback, removal; adapters for future models and optional explicitly enabled cloud APIs.
- Chat: streaming, cancellation, conversation history, model switch, export, local API.
- Memory: personal preferences, conversations, projects, procedures, documents, research sources, execution logs; inspect/edit/delete/export, retention, project isolation and retrieval with provenance.
- Voice: push-to-talk first, offline whisper.cpp, TTS adapter (Piper or compatible), language detection, English/Urdu/Sindhi targets, wake word, interruption, speaker recognition optional; test language quality, do not promise unsupported voices; speaker recognition not authentication.
- Vision and creative: screenshot/camera opt-in, OCR, multimodal model adapter, FFmpeg editing, document generation, optional image generation on capable hardware.
- Tools: scoped files, subprocess, browser Playwright, platform desktop adapters, authorized APIs, explicit tool schemas and audit trail.
- Agents: manager, developer, tester, researcher, marketing, social, designer, media, analyst, accounts, secretary, security, tutor, engineer, memory and operator. Logical roles sharing inference. Persistent project goals, delegation, schedules, retries, checkpoints, cancellation and reports. No continuous execution when host is off/disconnected; optional authorized always-on host later.
- Projects: separate workspaces, goals, deadlines, credentials, task queues, documents and reports. Examples: dispatching, call auditing, design studio, university and Indus itself. External publishing/commenting via authorized APIs, rate limits, deduplication, review rules; no spam or evasion.
- Self-extension: plugin manifests, staged branches, isolated dependency installs, tests, review, versioned activation and rollback. Core supervisor and recovery remain separate. No automatic retraining promise.
- UI: overview, chat, voice, agents, projects, models, workflows, tasks, research, creative, developer, terminal, knowledge, memory, plugins, security, hardware, updates, recovery, settings. Dark teal branding, accessible keyboard navigation, responsive layout, honest status indicators.
- Security: encrypted vault, owner authentication, scoped permissions, approvals for high-impact actions, local-only default, redacted logs, signed/verified updates where available, backups outside drive, emergency stop, prompt injection resistance.
## Portability
Target x86-64 Windows/Linux first. EFI FAT32, Linux EXT4, optional swap/zram, shared NTFS data; final sizes after device verification. Separate platform binaries and Linux executable dependencies; no hard-coded drive letters. Shared DB single writer, clean shutdown, integrity checks; avoid concurrent access. Never modify host disks by default. Test USB boot, secure boot compatibility and drivers on authorized hardware. Initial 1 TB target; HDD slower than SSD. Build portable application before OS integration.
## Nonfunctional requirements
8 GB ThinkPad baseline: one small model/agent at a time, no heavy mandatory frameworks. Larger computers enable larger models and concurrency only after benchmarks. Offline core; network tasks require internet. No hard-coded cloud credentials. Test Windows/Linux separately; report untested hardware. Release artifacts include checksums, licenses, recovery guide and reproducible build steps.
