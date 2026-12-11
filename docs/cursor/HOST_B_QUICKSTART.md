# Host B Quickstart

**Target:** i7-14700, 16 GB RAM, RTX 4060 8 GB, Windows 11 Enterprise  
**Requires:** Owner authorization on Host B. No automatic remote deploy/WoL.

## 1. Copy / clone

Place INDUS on local disk or SSD (`D:\INDUS\indus-cursor` or `<SSD>:\INDUS\app`).

## 2. Environment

```text
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -e .
```

## 3. Diagnostics

```text
.\.venv\Scripts\python.exe scripts\cursor\independent_engineer.py diagnose
.\.venv\Scripts\python.exe -c "from indus.gpu.detect import detect_nvidia; print(detect_nvidia(allow_live=True).to_dict())"
```

Expect: non-zero inference budget after 2 GiB reserve; NVIDIA device if driver present.

## 4. Local model (owner-provided)

1. Place approved GGUF under `models\`.
2. Start local llama.cpp (or compatible) OpenAI server on loopback.
3. Route:

```text
.\.venv\Scripts\python.exe scripts\cursor\independent_engineer.py models --models-dir models
```

## 5. Continuation review

```text
.\.venv\Scripts\python.exe scripts\cursor\independent_engineer.py continuation --path knowledge\trusted\CONTINUATION_PACKAGE.json
```

To authorize runnable goals after review: edit package `approved` only with owner intent, then:

```text
.\.venv\Scripts\python.exe scripts\cursor\independent_engineer.py continuation --authorize
```

(`grants_execution` must remain false.)

## 6. Live engineering (disposable template)

```text
.\.venv\Scripts\python.exe scripts\cursor\independent_engineer.py engineer --owner-auth --objective "Implement add(a,b)" --template benchmarks\se\projects\se01_python_function --base-url http://127.0.0.1:8080/v1 --model YOUR_MODEL_ID --work runtime-data\host-b-pipeline
```

Do **not** pass `--allow-fixture` for acceptance claims.

## 7. Full harness live

```text
.\.venv\Scripts\python.exe -m benchmarks.acceptance.full_harness --live --base-url http://127.0.0.1:8080/v1 --model YOUR_MODEL_ID
```

## Troubleshooting

| Symptom | Action |
|---------|--------|
| inference_budget 0 | Free RAM; close browsers; confirm 16 GB host |
| Live plan schema failed | Model not returning JSON — switch coding-oriented model |
| CUDA missing | CPU llama.cpp fallback; detect via toolchain |
| Drive letter changed | Re-run diagnose + manifest from new root |

## Safe stop / migrate

1. Finish or `recover --mark-interrupted`
2. Encrypted backup of home/data
3. Verify package manifest on destination
4. Resume with same continuation package + recovery store
