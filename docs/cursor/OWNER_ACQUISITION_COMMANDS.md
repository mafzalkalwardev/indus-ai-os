# Owner-facing acquisition commands

Three commands. No large downloads without explicit profile approval.

## 1. Acquire (plan first, then download after approval)

Plan (no network write):

```text
python scripts\cursor\acquire_artifacts.py plan --profile HOST_B
```

Download only after approving profile, external destination, and storage:

```text
python scripts\cursor\acquire_artifacts.py acquire --profile HOST_B --ssd-root E:\INDUS --approve-profile --i-understand-storage
```

SSD launcher equivalent: `deploy\ssd\launchers\indus-acquire.cmd …`

Profiles: `MINIMAL_TECHNICAL` (no models) | `MINIMAL` | `HOST_B` | `EXTENDED` | `COMPUTE_MESH`

Technical verification without models:

```text
python scripts\cursor\independent_engineer.py diagnose --technical
```

## 2. Verify

```text
set INDUS_SSD_ROOT=E:\INDUS
deploy\ssd\launchers\indus-verify-artifacts.cmd --profile HOST_B
```

Or:

```text
python scripts\cursor\acquire_artifacts.py verify --ssd-root E:\INDUS --profile HOST_B
```

## 3. Diagnose

```text
set INDUS_SSD_ROOT=E:\INDUS
set INDUS_ROOT=%INDUS_SSD_ROOT%\app
deploy\ssd\launchers\indus-diagnose.cmd
```
