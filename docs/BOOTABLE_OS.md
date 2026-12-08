# Debian live build and external installation plan

The image target is Debian 13 Trixie amd64 with XFCE, live-boot, Intel firmware, Syslinux for BIOS and GRUB for UEFI. The image includes the approved logo and a desktop diagnostics entry. Secure Boot is an acceptance check. The build selects signed Debian components when available. See [Debian's live-build configuration](https://manpages.debian.org/trixie/live-build/lb_config.1.en.html).

## Build and inspect in an isolated Debian environment

1. Choose and record a Debian Snapshot UTC timestamp with both Trixie and Trixie Security available. `python3 os/debian/build_live.py --snapshot "$INDUS_SNAPSHOT"` prints the mirrors, build arguments and derived `SOURCE_DATE_EPOCH`. Both archive signatures are checked. The build uses the pinned snapshots for resolution and accepts the expected expired freshness metadata for a historical snapshot. The installed system uses current Debian mirrors. [Debian Snapshot](https://snapshot.debian.org/) · [live-build configuration](https://manpages.debian.org/trixie/live-build/lb_config.1.en.html)
2. On an authorized Debian 13 amd64 build host, use a disposable VM with no physical drive passthrough, a dedicated scratch filesystem, and the Debian packages `live-build`, `debootstrap`, `debian-archive-keyring` and `xorriso`. With the required privileges, run `python3 os/debian/build_live.py --snapshot "$INDUS_SNAPSHOT" --build /path/to/new-build`. The directory must be new and its parent must already exist. A failed build leaves its log in place. Start a new build directory after diagnosis.
3. Preserve `build-inputs.json`, `build.log`, `chroot.packages.live`, `el-torito.txt`, `build-evidence.json` and the ISO. The evidence includes tool versions, input hashes, output hashes, and the two bootable El Torito catalog entries. Rebuild in a second directory with the same checkout, snapshot and tool versions and compare the ISO and package manifest SHA-256. Boot catalog inspection and matching builds are separate checks. [xorriso boot catalog reporting](https://manpages.debian.org/trixie/xorriso/osirrox.1.en.html)
4. Boot the verified ISO as read-only media in BIOS and UEFI guests. For Secure Boot, use UEFI firmware with enrolled trusted keys. In each guest, run `indus-diagnose` and verify the graphics session, boot mode, GPU, storage, networking and input. Use `indus-runtime /path/to/verified-portable-release` with a dedicated Linux Python 3.12 environment. Debian's default interpreter cannot be assumed to match the pinned Python runtime.

For file-only validation, run `python os/debian/prepare_live.py --stage build/indus-live` against a new directory under an existing build parent, then `python os/debian/prepare_live.py --verify build/indus-live`. Linux also validates shell syntax.

Prepare the portable application's Python dependencies separately from the ISO. Use a matching Linux CPython 3.12 environment and the release's [offline wheelhouse workflow](RELEASE.md#prepare-an-offline-python-environment), then use its `.venv` directly from the release directory.

## External installation

The staged live image is diagnostic and contains no unattended partitioner. For a permanent external installation, use the official Debian installer in a separately authorized session, first reproducing the procedure in a disposable VM. Identify the target by capacity, hardware serial and existing contents. Keep host disks disconnected from the install environment. Use the GPT layout in `os/debian/storage-layout.json` and put EFI files on the external ESP. Use the firmware boot menu and verify a host-independent removable boot path before reconnecting internal storage.

The external layout gives the Linux system its own ext4 volume. Keep the shared NTFS volume for runtime data, approved artifacts and exports. Mount by verified UUID with owner-only access, using an explicit mountpoint. Establish read-only access first and run `indus-diagnose /mnt/indus-shared` before allowing writes. Configure a relative data root under a portable home on the shared volume. Run only one runtime and unmount cleanly before changing operating systems.

With the authorized volume mounted writable, use `INDUS_PYTHON=/path/to/prepared/python indus-install-runtime /mnt/indus-shared /path/to/candidate.zip <trusted-sha256>` to stage an application release under its `indus` directory. The helper checks for an explicit ext4/NTFS mount and delegates ZIP verification to the trusted portable maintenance tool. It performs no mounting, partitioning or automatic activation. Inspect the result before activating with the offline maintenance command.

For recovery, boot the read-only live media, identify the external volume and check it read-only. Follow [runtime storage recovery](RECOVERY.md) to restore the separate SQLite backup. Preserve the prior installation and configurations until the recovery boot is verified.

Acceptance is pending an authorized VM build, BIOS/UEFI boot, Secure Boot check, removable storage exercise and physical boot with the external drive. No host bootloader or physical partition changes have been made.
