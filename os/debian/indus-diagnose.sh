#!/bin/sh
set -eu
if [ "$#" -gt 1 ]; then
    echo "Usage: indus-diagnose [explicit-mountpoint]" >&2
    exit 2
fi

inspect() {
    if ! "$@"; then printf '%s unavailable or failed\n' "$1"; fi
}

if [ -d /sys/firmware/efi ]; then
    printf 'Boot mode: UEFI\n'
    secure_boot=/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c
    # efivarfs stores four bytes of attributes before the variable value.
    value=$(od -An -j4 -N1 -tu1 "$secure_boot" 2>/dev/null | tr -d '[:space:]')
    case "$value" in
        1) printf 'Secure Boot: enabled\n' ;;
        0) printf 'Secure Boot: disabled\n' ;;
        *) printf 'Secure Boot: unknown\n' ;;
    esac
else
    printf 'Boot mode: BIOS or EFI unavailable\n'
fi
printf '\nKernel and architecture\n'
uname -srmo
printf '\nPCI devices and in-use drivers\n'
inspect lspci -k
printf '\nUSB devices\n'
inspect lsusb
printf '\nInstalled firmware packages\n'
dpkg-query -W -f '${db:Status-Abbrev} ${Package} ${Version}\n' 'firmware-*' 2>/dev/null |
    awk '$1 == "ii" { print $2, $3 }'
printf '\nStorage and mount state\n'
lsblk -o NAME,TYPE,TRAN,HOTPLUG,SIZE,FSTYPE,UUID,LABEL,RO,RM,MOUNTPOINTS
if [ "$#" -eq 1 ]; then
    printf '\nChosen storage mount\n'
    if ! findmnt --mountpoint "$1" --output TARGET,SOURCE,FSTYPE,UUID,OPTIONS; then
        echo "Select an exact mounted directory." >&2
        exit 2
    fi
fi
