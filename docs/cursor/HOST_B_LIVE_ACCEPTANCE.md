# Host B — First Live Acceptance Test

**Do not claim acceptance from fixtures.**

## Preconditions (owner)

- [ ] SSD populated per `DEPLOYMENT_INVENTORY.md`
- [ ] Portable Python resolves via `launchers\resolve-python.cmd`
- [ ] CUDA or CPU `llama-server.exe` present
- [ ] Coding GGUF present under `models\coding\`
- [ ] Continuation package still `approved: false` unless intentionally authorized via sidecar
- [ ] ≥10 GiB free; respect 2 GiB RAM reserve

## Exact commands

```text
set INDUS_SSD_ROOT=D:\INDUS
set INDUS_ROOT=%INDUS_SSD_ROOT%\app
cd /d %INDUS_SSD_ROOT%

launchers\indus-diagnose.cmd
```

Expect: module health ok; models present; inference budget > 0 on 16 GB host.

```text
launchers\indus-start-inference.cmd "%INDUS_SSD_ROOT%\models\coding\YOUR_CODING_MODEL.gguf"
```

In a second terminal:

```text
set INDUS_SSD_ROOT=D:\INDUS
set INDUS_ROOT=%INDUS_SSD_ROOT%\app
set INDUS_PRODUCTION=1
launchers\indus-engineer.cmd --owner-auth --require-live --objective "Implement add(a, b) returning the sum" --template benchmarks\se\projects\se01_python_function --base-url http://127.0.0.1:8080/v1 --model YOUR_SERVED_MODEL_ID --work %INDUS_SSD_ROOT%\workspaces\live-accept-1
```

Optional full harness:

```text
"%INDUS_PYTHON%" -m benchmarks.acceptance.full_harness --live --base-url http://127.0.0.1:8080/v1 --model YOUR_SERVED_MODEL_ID --work %INDUS_SSD_ROOT%\workspaces\harness
```

## Pass criteria

1. `live_model: true`
2. No `--allow-fixture`
3. Tests pass; git checkpoint created
4. Experience recorded with live provenance
5. Diagnose still healthy after shutdown/restart

## Fail / troubleshoot

| Issue | Action |
|-------|--------|
| Portable Python missing | Install embeddable/portable 3.12 to toolchains\python |
| budget 0 | Free RAM; close apps |
| plan schema failed | Switch coding model; check server logs |
| CUDA fail | Use CPU server launcher path |
