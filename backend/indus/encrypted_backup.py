"""Authenticated offline backups of the portable SQLite store."""

from contextlib import closing
import os
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from indus.lifecycle import backup_memory
from indus.owner_access import derive


MAGIC = b"INDUS-SQLITE\x01"
HEADER_BYTES = len(MAGIC) + 16 + 12
TAG_BYTES = 16
CHUNK_BYTES = 256 * 1024


def encrypt_backup(source: Path, destination: Path, passphrase: str):
    parent = destination.expanduser().absolute().parent
    destination = parent / destination.name
    if destination.exists() or destination.is_symlink():
        raise ValueError("Backup destination already exists")

    # Keep plaintext scratch data inside the stopped, owner-managed home.
    with TemporaryDirectory(dir=source.parent, prefix=".indus-backup-") as scratch:
        snapshot = Path(scratch) / "snapshot.sqlite3"
        backup_memory(source, snapshot)
        salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        header = MAGIC + salt + nonce
        encryptor = Cipher(algorithms.AES(derive(passphrase, salt)), modes.GCM(nonce)).encryptor()
        encryptor.authenticate_additional_data(header)
        with TemporaryDirectory(dir=parent, prefix=".indus-encrypted-") as output:
            pending = Path(output) / "backup"
            with snapshot.open("rb") as original, pending.open("xb") as encrypted:
                encrypted.write(header)
                while chunk := original.read(CHUNK_BYTES):
                    encrypted.write(encryptor.update(chunk))
                encrypted.write(encryptor.finalize() + encryptor.tag)
                encrypted.flush()
                os.fsync(encrypted.fileno())
            os.link(pending, destination)


def decrypt_snapshot(source: Path, destination: Path, passphrase: str):
    with source.open("rb") as encrypted:
        header = encrypted.read(HEADER_BYTES)
        if len(header) != HEADER_BYTES or not header.startswith(MAGIC):
            raise ValueError("Unsupported encrypted backup format")
        remaining = os.fstat(encrypted.fileno()).st_size - HEADER_BYTES - TAG_BYTES
        if remaining <= 0:
            raise ValueError("Encrypted backup is truncated")
        salt, nonce = header[len(MAGIC):-12], header[-12:]
        decryptor = Cipher(algorithms.AES(derive(passphrase, salt)), modes.GCM(nonce)).decryptor()
        decryptor.authenticate_additional_data(header)
        with destination.open("xb") as snapshot:
            while remaining:
                chunk = encrypted.read(min(remaining, CHUNK_BYTES))
                if not chunk:
                    raise ValueError("Encrypted backup is truncated")
                snapshot.write(decryptor.update(chunk))
                remaining -= len(chunk)
            tag = encrypted.read(TAG_BYTES)
            if len(tag) != TAG_BYTES or encrypted.read(1):
                raise ValueError("Encrypted backup size changed")
            try:
                snapshot.write(decryptor.finalize_with_tag(tag))
            except InvalidTag:
                raise ValueError("Backup authentication failed") from None
            snapshot.flush()
            os.fsync(snapshot.fileno())


def restore_backup(source: Path, destination: Path, passphrase: str):
    for suffix in ("", "-wal", "-shm", "-journal"):
        path = destination.with_name(destination.name + suffix)
        if path.exists() or path.is_symlink():
            raise ValueError("Restore requires a new runtime data directory without an existing database")
    with TemporaryDirectory(dir=destination.parent, prefix=".indus-restore-") as scratch:
        pending = Path(scratch) / "snapshot.sqlite3"
        decrypt_snapshot(source, pending, passphrase)
        with closing(sqlite3.connect(pending.as_uri() + "?mode=ro", uri=True)) as snapshot:
            if snapshot.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("Restored database failed its integrity check")
        os.link(pending, destination)
