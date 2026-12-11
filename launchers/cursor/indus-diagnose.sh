#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
if [[ -x .venv/bin/python ]]; then
  .venv/bin/python scripts/cursor/independent_engineer.py diagnose
else
  python3 scripts/cursor/independent_engineer.py diagnose
fi
