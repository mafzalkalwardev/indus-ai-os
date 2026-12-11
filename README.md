# INDUS AI OS
Your Intelligence. Your Infrastructure.

The portable runtime provides local chat and persistent conversation history. The bootable operating system, model artifacts and credentials are separate milestones. Development checkpoints are tracked in the private [GitHub repository](https://github.com/mafzalkalwardev/indus-ai-os).

## Clean development install

Use Python 3.12 from the repository root. On Windows PowerShell:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt -e .
.venv/Scripts/python -m pytest
.venv/Scripts/indus
```

On Linux:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt -e .
.venv/bin/python -m pytest
.venv/bin/indus
```

With the server running, request `http://127.0.0.1:8765/health` and expect `{"status":"ok"}`. Press Ctrl+C to stop the server.

Visit `/docs` on the same loopback origin for the conversation API. Conversations are scoped by a project slug and stored under the configured `data_root` in `memory.sqlite3`. Export a conversation as JSON from its export route. Chat streams `delta`, `done` and `error` events. Disconnection cancels the request and leaves any already-saved user message available in history.

The launcher resolves the runtime home from `--home`, then `INDUS_HOME`, then the editable checkout. Set an explicit home when using a non-editable install. The runtime reads `config/runtime-defaults.json` under that home, with secure built-in defaults for absent settings. Relative `data_root` values resolve under the home. Choose a loopback IP and a valid port if overriding the listener. Use `requirements.txt` in place of `requirements-dev.txt` for runtime dependencies only.

See [current state](docs/CURRENT_STATE.md), [roadmap](docs/ROADMAP.md) and [architecture](docs/ARCHITECTURE.md). Resume development with [the resume prompt](prompts/RESUME.md).

Run `indus hardware` through the same environment to inspect RAM, storage, CPU and GPU data and the current inference budget. JSON `null` means an unknown measurement. The Windows adapter queries DXGI and Direct3D for GPU memory classification. The Linux adapter reads procfs and DRM sysfs and reports dedicated VRAM when the Xe driver exposes a physical size. GPU memory is excluded from the CPU inference budget. A single inference slot is allowed when RAM remains after the host reserve.

## Dashboard

Creative Studio exposes installed media capabilities. FFmpeg on PATH enables image thumbnails, short MP4 clips and PCM WAV export. Document text extraction accepts UTF-8 text, Markdown and DOCX. OCR uses installed Windows OCR or Tesseract with FFmpeg. Multimodal description and image generation require separately configured providers.

The Projects screen selects a workspace for conversations, tools, workflow tasks and research. The Knowledge screen indexes pasted UTF-8 text and local text/Markdown files up to 256 KiB. Research builds cited excerpts from indexed sources. Optional URL import requires `network_tools_enabled` and a project-specific `config/research-policy.json` containing `{"approved_origins":{"local":["https://approved.example"]}}`. The importer permits public HTTPS addresses, verifies the approved TLS hostname, disallows redirects and stores retrieved text as untrusted source data.

To build the dashboard, run `npm ci`, `npm run typecheck` and `npm run build` in `frontend/` with Node 24. Start the Python runtime and open `http://127.0.0.1:8765/`. The production dashboard is served from the local API origin. Run `npm run smoke` in `frontend/` to test against a temporary runtime using installed Microsoft Edge, or set `INDUS_SMOKE_BROWSER` to a compatible Chromium executable.

## Portable launch and recovery

The Voice screen uses installed Windows speech engines when available. It supports opt-in microphone capture, mono 16 kHz PCM16 WAV upload, text-to-speech playback and transcript history. The wake word is checked only against explicitly captured speech. The current Windows host was verified for en-US using a virtual microphone. Other languages appear only when the installed provider advertises them, and each requires its own quality test.

After setting up the pinned Python 3.12 environment on the current OS, start with `./launchers/windows/start.ps1` in PowerShell or `sh launchers/linux/start.sh` on Linux. Both launchers default to the checkout and its platform-specific `.venv`. Set `INDUS_HOME` to move the runtime home and `INDUS_PYTHON` to use a different prepared interpreter. Stop the foreground launcher with Ctrl+C before unplugging or moving storage. Recreate virtual environments on the destination OS rather than copying them.

Use Windows `-Mode prepare` or Linux `prepare` to initialize/migrate conversation storage offline. Back up before switching application versions. Use Windows `-Mode backup -BackupPath <new-file>` or Linux `backup --backup-to <new-file>` while the runtime is stopped. An existing backup is preserved. Backups require a destination filesystem with hard-link support, such as NTFS or ext4. See [storage recovery](docs/RECOVERY.md).

## Local text completion

Use a compatible llama.cpp server and a local GGUF you have approved. Start the server on loopback with one slot and CPU-only inference. Pass an absolute path to the GGUF and set the server alias to the manifest ID. Set a context size at or below the manifest's `context_tokens`. The adapter probes the server's health, model list, artifact path, context and slot count before sending the prompt. [llama.cpp HTTP server documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

Create `config/models.json` under the runtime home. Add entries in preferred-to-fallback order. Each entry has these fields:

| Field | Value |
| --- | --- |
| `id` | Server alias using letters, digits, periods, hyphens or underscores |
| `artifact` | GGUF path, absolute or relative to the runtime home |
| `endpoint` | Owner-managed server URL, such as `http://127.0.0.1:8080` |
| `context_tokens` | Maximum configured server context |
| `kv_bytes_per_token` | Estimated KV cache bytes per token for this model and server configuration |
| `runtime_overhead_bytes` | Runtime estimate in bytes, with a 256 MiB minimum |
| `download` | Optional approved source with `url`, `size_bytes` and a list of exact `redirect_hosts` |

The manifest's top-level object contains a `models` array. The RAM check adds the GGUF file size, KV estimate for the full configured context, and runtime overhead, and compares that total with the RAM left after the host reserve. A running server can reduce available RAM and cause this conservative check to reject it.

Use `indus inspect-gguf --gguf /path/to/model.gguf` to read architecture, context and other selected metadata before registration. The command accepts GGUF v2 little-endian and v3 little- or big-endian files within its metadata limits. Tensor loading and backend compatibility require a separate check.

To import an approved local model, place its GGUF inside the runtime storage and prepare one JSON record using the fields above, including the reviewed license and trusted SHA-256. Stop INDUS and run `indus --home /path/to/home register-model --model-record /path/to/record.json`. The command verifies the artifact and appends its record atomically. A duplicate ID leaves the existing manifest intact.

Managed downloads also require a SHA-256 in `sha256`, a license in `license`, and a relative `artifact` path inside the configured runtime storage. With owner access initialized and network tools enabled, use **Approve download** in Models. Cancel keeps the received bytes. Approve again to resume from the last saved byte if the source supplies a strong ETag and honors the range. The app checks the full size and checksum before installing the artifact, and checks the inference budget separately before starting the model. The private partial files and completed weights belong in runtime storage. [HTTP range and validator semantics](https://www.rfc-editor.org/rfc/rfc9110.html#name-range-requests)

Run `indus infer --max-tokens 16` through the same environment and pipe a UTF-8 prompt to stdin. Output streams to stdout. Ctrl+C closes the client request. A backend failure before output can select a fallback. A failure after output returns a nonzero exit status with the partial text already written. Windows tests use mocked llama.cpp responses. Live CPU inference, streaming, cancellation, shutdown and dashboard API persistence were verified with Stories260K for technical testing. Conversational Qwen verification remains pending until the measured inference budget meets its model-specific requirement; see [current acceptance](docs/ACCEPTANCE_MATRIX.md).
