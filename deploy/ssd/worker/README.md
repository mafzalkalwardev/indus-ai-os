# Authorized Compute Mesh Worker Package

## Contents (on SSD)

- `app/worker/` — portable worker package  
- `launchers/indus-mesh-worker.cmd` — local demo / loopback pairing  
- Master enrollment secret is **never** embedded in git; distribute out-of-band

## Local multi-process verification (no network scan)

```text
set INDUS_ROOT=<ssd>\app
set PYTHONPATH=%INDUS_ROOT%\backend;%INDUS_ROOT%
%INDUS_PYTHON% -c "from pathlib import Path; from indus.mesh.process_runtime import run_mesh_process_scenario; print(run_mesh_process_scenario(Path('runtime-data/mesh-verify')).to_dict())"
```

## Physical worker (authorized hosts only)

1. Owner distributes enrollment secret securely.
2. Start master on authorized host (loopback default).
3. Pair worker with secret; verify heartbeat and task lease.
4. Revoke on compromise.

Do not send WoL or enroll devices without explicit authorization.
