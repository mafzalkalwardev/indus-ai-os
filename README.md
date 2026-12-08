# INDUS AI OS
Your Intelligence. Your Infrastructure.

The portable runtime currently provides a local health endpoint. The bootable operating system, models and credentials are separate milestones.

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

The launcher resolves the runtime home from `--home`, then `INDUS_HOME`, then the editable checkout. Set an explicit home when using a non-editable install. The runtime reads `config/runtime-defaults.json` under that home, with secure built-in defaults for absent settings. Relative `data_root` values resolve under the home. Choose a loopback IP and a valid port if overriding the listener. Use `requirements.txt` in place of `requirements-dev.txt` for runtime dependencies only.

See [current state](docs/CURRENT_STATE.md), [roadmap](docs/ROADMAP.md) and [architecture](docs/ARCHITECTURE.md). Resume development with [the resume prompt](prompts/RESUME.md).

Run `indus hardware` through the same environment to inspect RAM, storage, CPU and GPU data and the current inference budget. JSON `null` means an unknown measurement. The Windows adapter queries DXGI and Direct3D for GPU memory classification. The Linux adapter reads procfs and DRM sysfs and reports dedicated VRAM when the Xe driver exposes a physical size. GPU memory is excluded from the CPU inference budget. A single inference slot is allowed when RAM remains after the host reserve.
