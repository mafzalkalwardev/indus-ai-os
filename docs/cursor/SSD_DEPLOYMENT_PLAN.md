# 1 TB External SSD Deployment Plan

**Do not format disks or modify boot configuration from INDUS automation.**

## Layout (drive-letter agnostic)

```text
<SSD>:\INDUS\
  app\                 # relocatable checkout or release package
  toolchains\          # portable Python/Node/Git manifests (populate after approval)
  models\              # GGUF artifacts + manifests (owner-approved downloads)
  data\                # persistent encrypted owner data / knowledge / experience
  workspaces\          # disposable engineering workspaces
  snapshots\           # recovery snapshots
  launchers\           # Windows/Linux start scripts
  docs\                # offline copies of quickstart + continuation
```

## Changing drive letters

- Prefer relative paths from launcher working directory.
- Use `indus.toolchain.paths.normalize_root` / package manifest verification after move.
- Re-run: `independent_engineer.py diagnose` and `manifest`.

## Bootable Linux

- Coordinate with Codex Debian live-build artifacts; do not rebuild ISO without authorization.
- Shared `data\` and `models\` mounts when dual-booting the same SSD.

## Portable Windows / Linux

- Windows: `launchers\cursor\indus-diagnose.cmd`, `indus-engineer.cmd`
- Linux: `launchers/cursor/indus-diagnose.sh` (prepared; executable bit set on Linux hosts)

## Integrity

```text
python scripts\cursor\independent_engineer.py manifest --out data\package-manifest.json
```

Verify after copy/migrate by rebuilding and comparing digests.

## Encrypted private data

- Use existing `indus` encrypted backup/restore commands for SQLite homes.
- Never commit vaults, credentials, or model weights to GitHub.
