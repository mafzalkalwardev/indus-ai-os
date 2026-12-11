# MINIMAL_TECHNICAL profile

Optional acquisition/operation mode for Host A when **no external SSD** and **no large model downloads** are authorized.

## What it is

- Portable CPython embed archive + MinGit + local wheelhouse build.
- Module/package/pytest technical verification.
- `independent_engineer.py diagnose --technical`

## What it is not

- Not conversational intelligence.
- Not independent coding acceptance.
- Not a substitute for HOST_B live GGUF engineering.

## Sizes (planning)

| Item | Bytes (known/estimate) |
|------|------------------------|
| Known downloads | ~63.7 MB |
| Wheelhouse estimate | ~80 MB |
| Recommended free | ~0.6 GB |

Still respect the **10 GiB free storage floor** on the volume after install and the **2 GiB RAM reserve**.

## Owner command (after approval only)

```text
python scripts\cursor\acquire_artifacts.py plan --profile MINIMAL_TECHNICAL
python scripts\cursor\acquire_artifacts.py acquire --profile MINIMAL_TECHNICAL --ssd-root D:\INDUS\toolchains-staging --approve-profile --i-understand-storage
```

Prefer staging under an owner-chosen path that leaves ≥10 GiB free. Do not treat tool presence as model capability.
