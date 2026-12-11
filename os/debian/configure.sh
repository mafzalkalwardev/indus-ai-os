#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
test -f config/package-lists/indus.list.chroot
for config in all binary bootstrap chroot common source; do
    test ! -e "config/$config" || { echo "Use a fresh staging directory." >&2; exit 1; }
done
command -v lb >/dev/null || { echo "Install Debian live-build in the authorized build VM." >&2; exit 1; }
lb config --ignore-system-defaults --mode debian --distribution trixie --architecture amd64 \
    --binary-image iso-hybrid --bootloaders "syslinux grub-efi" --uefi-secure-boot auto \
    --archive-areas "main non-free-firmware" --firmware-chroot true --firmware-binary true \
    --debian-installer none --iso-volume "INDUS_LIVE" --iso-application "INDUS AI OS" \
    --image-name indus-live --checksums sha256 "$@"
