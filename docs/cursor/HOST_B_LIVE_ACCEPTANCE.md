# Host B — First Live Acceptance Test

**Do not claim acceptance from fixtures.**

## Preconditions (owner)

- [ ] HOST_B profile acquired to external SSD and verified (`indus-verify-artifacts.cmd --profile HOST_B`)
- [ ] Portable Python resolves via `launchers\resolve-python.cmd`
- [ ] CUDA llama-server extracted under `toolchains\llama-cpp-cuda\` (CPU fallback under `toolchains\llama-cpp-cpu\`)
- [ ] Models present:
  - `models\chat\qwen2.5-3b-instruct-q4_k_m.gguf`
  - `models\coding\qwen2.5-coder-7b-instruct-q4_k_m.gguf`
- [ ] Continuation package still `approved: false` unless intentionally authorized via sidecar
- [ ] ≥10 GiB free after install; respect 2 GiB RAM reserve

## Exact commands

Replace `E:\INDUS` with the approved external SSD root.

```text
set INDUS_SSD_ROOT=E:\INDUS
set INDUS_ROOT=%INDUS_SSD_ROOT%\app
cd /d %INDUS_SSD_ROOT%

launchers\indus-diagnose.cmd
```

Expect: module health ok; models present; inference budget > 0 on 16 GB host.

```text
launchers\indus-start-inference.cmd "%INDUS_SSD_ROOT%\models\coding\qwen2.5-coder-7b-instruct-q4_k_m.gguf"
```

In a second terminal:

```text
set INDUS_SSD_ROOT=E:\INDUS
set INDUS_ROOT=%INDUS_SSD_ROOT%\app
set INDUS_PRODUCTION=1
launchers\indus-engineer.cmd --owner-auth --require-live --objective "Implement add(a, b) returning the sum" --template benchmarks\se\projects\se01_python_function --base-url http://127.0.0.1:8080/v1 --model qwen2.5-coder-7b-instruct-q4_k_m --work %INDUS_SSD_ROOT%\workspaces\live-accept-1
```

Optional full harness:

```text
"%INDUS_RESOLVED_PYTHON%" -m benchmarks.acceptance.full_harness --live --base-url http://127.0.0.1:8080/v1 --model qwen2.5-coder-7b-instruct-q4_k_m --work %INDUS_SSD_ROOT%\workspaces\harness
```

Shutdown:

```text
launchers\indus-shutdown.cmd
```

## Pass criteria

1. `live_model: true`
2. No `--allow-fixture`
3. Tests pass; git checkpoint created
4. Experience recorded with live provenance
5. Diagnose still healthy after shutdown/restart
6. Fixture attempt without `--allow-fixture` is rejected

## Fail / troubleshoot

| Issue | Action |
|-------|--------|
| Portable Python missing | Acquire MINIMAL/HOST_B; extract embeddable 3.12 |
| budget 0 | Free RAM; close apps; keep 2 GiB reserve |
| plan schema failed | Confirm coding GGUF; check llama-server logs / chat template |
| CUDA fail | Fall back to CPU zip under `toolchains\llama-cpp-cpu\` |
| checksum mismatch | Re-download with acquire; do not invent replacement hashes |
