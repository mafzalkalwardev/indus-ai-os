from contextlib import closing
import sqlite3
import sys

import pytest

from indus.encrypted_backup import encrypt_backup, restore_backup
from indus.main import main


def test_encrypted_backup_authenticates_before_publishing(tmp_path):
    original = tmp_path / "memory.sqlite3"
    archive = tmp_path / "snapshot.indus"
    recovered = tmp_path / "recovered"
    recovered.mkdir()
    destination = recovered / "memory.sqlite3"
    passphrase = "Disposable backup passphrase"
    with closing(sqlite3.connect(original)) as db:
        db.execute("CREATE TABLE evidence (value BLOB)")
        payload = b"Private fixture content" * 20000
        db.execute("INSERT INTO evidence VALUES (?)", (payload,))
        db.commit()

    encrypt_backup(original, archive, passphrase)
    encrypted = archive.read_bytes()
    assert b"SQLite format 3" not in encrypted and b"Private fixture content" not in encrypted
    for data, secret in ((encrypted, "Another fixture passphrase"),
                         (encrypted[:-1] + bytes([encrypted[-1] ^ 1]), passphrase),
                         (encrypted[:40], passphrase)):
        untrusted = tmp_path / "untrusted.indus"
        untrusted.write_bytes(data)
        with pytest.raises(ValueError):
            restore_backup(untrusted, destination, secret)
        assert list(recovered.iterdir()) == []

    sidecar = recovered / "memory.sqlite3-wal"
    sidecar.touch()
    with pytest.raises(ValueError, match="existing database"):
        restore_backup(archive, destination, passphrase)
    sidecar.unlink()
    restore_backup(archive, destination, passphrase)
    with closing(sqlite3.connect(destination)) as db:
        assert db.execute("SELECT value FROM evidence").fetchone()[0] == payload
    with pytest.raises(ValueError, match="existing database"):
        restore_backup(archive, destination, passphrase)
    with pytest.raises(ValueError, match="already exists"):
        encrypt_backup(original, archive, passphrase)
    assert archive.read_bytes() == encrypted


def test_offline_commands_restore_to_new_home(tmp_path, monkeypatch):
    home = tmp_path / "original"
    restored = tmp_path / "restored"
    archive = tmp_path / "backup.indus"

    def command(home, *args):
        monkeypatch.setattr(sys, "argv", ["indus", "--home", str(home), *args])
        main()

    monkeypatch.setattr("indus.main.require_terminal", lambda: None)
    monkeypatch.setattr("getpass.getpass", lambda _: "Disposable CLI archive password")
    command(home, "prepare")
    command(home, "backup-encrypted", "--backup-to", str(archive))
    command(restored, "restore-encrypted", "--backup-from", str(archive))
    assert (restored / "runtime-data/memory.sqlite3").is_file()
