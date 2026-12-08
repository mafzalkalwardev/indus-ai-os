# Debian live build and external installation plan

The image target is Debian 13 Trixie amd64 with XFCE, live-boot, Intel firmware, Syslinux for BIOS and GRUB for UEFI. The image includes the approved logo and a desktop diagnostics entry. Secure Boot is an acceptance check. The build selects signed Debian components when available. See [Debian's live-build configuration](https://manpages.debian.org/trixie/live-build/lb_config.1.en.html).

## Build and inspect in an isolated Debian environment

1. Run `python os/debian/prepare_live.py --stage build/indus-live` once against a new directory under an existing build parent. Run `python os/debian/prepare_live.py --verify build/indus-live` to verify input hashes before building. On Linux the script also checks shell syntax.
2. Use a resource-appropriate Debian 13 amd64 VM with `live-build`, free build space, an isolated virtual disk, and no physical drive passthrough. Run `sh configure.sh` from the staged directory. Inspect the resulting configuration before running `lb build` with the necessary privileges inside that VM.
3. Inspect the resulting ISO using `xorriso -indev <image.iso> -report_el_torito plain`. Record its SHA-256, both boot entries, and the resolved package manifest. Boot with read-only ISO media in a BIOS VM and a UEFI VM. For Secure Boot, use firmware with enrolled trusted keys and verify actual boot behavior.
4. Run `indus-diagnose` inside the guest. Verify the graphics session, boot mode, GPU, storage, networking and input. Use `indus-runtime /path/to/verified-portable-release` with a dedicated Linux Python 3.12 environment and dashboard build. Debian's default interpreter cannot be assumed to match the pinned Python runtime.

## External installation

The staged live image is diagnostic and contains no unattended partitioner. For a permanent external installation, use the official Debian installer in a separately authorized session, first reproducing the procedure in a disposable VM. Identify the target by capacity, hardware serial and existing contents. Keep host disks disconnected from the install environment. Use the GPT layout in `os/debian/storage-layout.json` and put EFI files on the external ESP. Use the firmware boot menu and verify a host-independent removable boot path before reconnecting internal storage.

The external layout gives the Linux system its own ext4 volume. Keep the shared NTFS volume for runtime data, approved artifacts and exports. Mount by verified UUID with owner-only access, using an explicit mountpoint. Establish read-only access first and run `indus-diagnose /mnt/indus-shared` before allowing writes. Configure a relative data root under a portable home on the shared volume. Run only one runtime and unmount cleanly before changing operating systems.

With the authorized volume mounted writable, use `INDUS_PYTHON=/path/to/prepared/python indus-install-runtime /mnt/indus-shared /path/to/candidate.zip <trusted-sha256>` to stage an application release under its `indus` directory. The helper checks for an explicit ext4/NTFS mount and delegates ZIP verification to the trusted portable maintenance tool. It performs no mounting, partitioning or automatic activation. Inspect the result before activating with the offline maintenance command.

For recovery, boot the read-only live media, identify the external volume and check it read-only. Follow [runtime storage recovery](RECOVERY.md) to restore the separate SQLite backup. Preserve the prior installation and configurations until the recovery boot is verified.

Acceptance is pending an authorized VM build, BIOS/UEFI boot, Secure Boot check, removable storage exercise and physical boot with the external drive. No host bootloader or physical partition changes have been made.
