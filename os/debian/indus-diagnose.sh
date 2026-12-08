#!/bin/sh
set -eu
printf 'Boot mode: '
if [ -d /sys/firmware/efi ]; then printf 'UEFI\n'; else printf 'BIOS\n'; fi
printf '\nKernel and architecture\n'
uname -srmo
printf '\nPCI devices and in-use drivers\n'
lspci -k
printf '\nUSB devices\n'
lsusb
printf '\nStorage and mount state\n'
lsblk -o TYPE,SIZE,FSTYPE,LABEL,RO,RM,MOUNTPOINTS
if [ "$#" -eq 1 ]; then
    printf '\nChosen storage mount\n'
    findmnt --mountpoint "$1" --output TARGET,FSTYPE,OPTIONS
fi
