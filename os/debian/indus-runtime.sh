#!/bin/sh
set -eu
if [ "$#" -lt 1 ]; then
    echo "Usage: indus-runtime /path/to/verified-portable-release [indus arguments]" >&2
    exit 2
fi
root=$(CDPATH= cd -- "$1" && pwd -P)
shift
launcher="$root/launchers/linux/start.sh"
test -f "$launcher" || { echo "INDUS Linux launcher missing from release." >&2; exit 1; }
exec sh "$launcher" "$@"
