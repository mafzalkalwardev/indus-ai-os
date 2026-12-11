# Runtime storage recovery

## Encrypted SQLite backup

Stop the runtime, then run `indus --home /path/to/current-home backup-encrypted --backup-to /path/to/new-file.indus` from a terminal. Use the separate backup passphrase when prompted. To recover, run `indus --home /path/to/new-home restore-encrypted --backup-from /path/to/file.indus`. The restore requires a destination without an existing database or SQLite sidecars and verifies both the archive authentication tag and SQLite integrity before publishing.

Only the SQLite store is included. The source and restore homes briefly contain private plaintext scratch files under their existing OS permissions. Keep both homes protected and save the passphrase separately. Preserve the encrypted vault, owner configuration, and approved artifacts separately. The destination filesystem must support hard links, such as NTFS or ext4. [AES-GCM authentication](https://cryptography.io/en/stable/hazmat/primitives/symmetric-encryption/#cryptography.hazmat.primitives.ciphers.modes.GCM)

## SQLite backup and restore

1. Stop the runtime and any other process using the selected shared storage. Confirm the server has shut down before unplugging portable media.
2. Run the offline backup command before an upgrade or move. Keep the resulting snapshot on separate protected storage. The backup covers conversation SQLite data. Copy config and approved model artifacts separately using the same stopped-runtime window.
3. To validate a backup with Python 3.12, open the file read-only using SQLite and require `PRAGMA quick_check` to return `ok`. Test your restore in a new temporary runtime home first.
4. If recovery is needed, preserve the old runtime directory as a rollback copy. Create a new storage directory and place a copy of the verified snapshot there as `memory.sqlite3`. Point `data_root` in `config/runtime-defaults.json` to the recovered storage and run the launcher in prepare mode.
5. Start the runtime. Verify that the expected conversations and messages are available. Keep the original data and backup until the restore has been verified.

The launcher refuses a storage directory already opened by another runtime. The lock is released by process exit. A remaining `runtime.lock` file is normal. Use one host at a time and disable Windows Fast Startup before sharing an NTFS volume with a Linux installation. Linux host and removable-volume evidence are tracked separately.
