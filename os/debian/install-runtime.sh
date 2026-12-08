#!/bin/sh
set -eu
if [ "$#" -ne 3 ] || [ -z "${INDUS_PYTHON:-}" ]; then
    echo "Set INDUS_PYTHON to the prepared trusted interpreter, then pass mountpoint, ZIP and trusted SHA-256." >&2
    exit 2
fi
mountpoint=$(CDPATH= cd -- "$1" && pwd -P)
if [ "$mountpoint" = "/" ]; then
    echo "Select an explicitly mounted external volume." >&2
    exit 2
fi
if ! mount_state=$(findmnt --noheadings --raw --output FSTYPE,OPTIONS --mountpoint "$mountpoint"); then
    echo "Select an explicit mountpoint, not a directory within another volume." >&2
    exit 2
fi
if [ "$(printf '%s\n' "$mount_state" | wc -l)" -ne 1 ]; then
    echo "Select a mountpoint with one visible filesystem." >&2
    exit 2
fi
read -r filesystem options <<EOF
$mount_state
EOF
case "$filesystem" in
    ext4|ntfs|ntfs3|fuseblk) ;;
    *) echo "Select an ext4 or NTFS external mountpoint." >&2; exit 2 ;;
esac
case ",$options," in
    *,ro,*) echo "The selected volume is mounted read-only." >&2; exit 2 ;;
    *,rw,*) ;;
    *) echo "The selected volume has no confirmed write access." >&2; exit 2 ;;
esac
test -x "$INDUS_PYTHON"
home="$mountpoint/indus"
if [ -L "$home" ]; then
    echo "INDUS home cannot be a symbolic link." >&2
    exit 2
fi
if ! "$INDUS_PYTHON" -c 'import sys; assert sys.version_info[:2] == (3, 12); import indus.maintenance'; then
    echo "A prepared Python 3.12 INDUS environment is required." >&2
    exit 2
fi
"$INDUS_PYTHON" -m indus.maintenance --home "$home" stage release "$2" --sha256 "$3"
printf '%s\n' "Release staged under $home. Review it and use the explicit maintenance activation command."
