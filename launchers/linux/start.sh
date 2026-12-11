#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd -P)
python_path=${INDUS_PYTHON:-"$root/.venv/bin/python"}
home_path=${INDUS_HOME:-"$root"}
if [ ! -x "$python_path" ]; then
    echo "Portable Python is missing. Install the pinned project environment or set INDUS_PYTHON." >&2
    exit 1
fi
if ! "$python_path" -c 'import sys; assert sys.version_info[:2] == (3, 12); import fastapi, httpx, pydantic, uvicorn, indus'; then
    echo "Verify Python 3.12 and install the pinned INDUS dependencies." >&2
    exit 1
fi
exec "$python_path" -m indus --home "$home_path" "$@"
