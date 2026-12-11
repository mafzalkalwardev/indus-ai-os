"""Portable single-runtime lock and offline SQLite backup."""

from contextlib import contextmanager, closing
import errno
import os
from pathlib import Path
import sqlite3
import sys


class RuntimeBusy(ValueError):
    pass


@contextmanager
def runtime_lock(data_path: Path):
    data_path.mkdir(parents=True, exist_ok=True)
    # Keep the inode after release so every process synchronizes on the same file.
    with (data_path / "runtime.lock").open("a+b", buffering=0) as lock:
        lock.seek(0)
        if sys.platform == "win32":
            import msvcrt

            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                raise RuntimeBusy("The runtime storage is already in use") from error
        elif sys.platform == "linux":
            import fcntl

            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RuntimeBusy("The runtime storage is already in use") from error
        else:
            raise ValueError("Portable runtime locking supports Windows and Linux")
        yield


def backup_memory(source: Path, destination: Path):
    if not source.is_file():
        raise ValueError("No conversation database is available to back up")
    destination = destination.expanduser().resolve()
    if not destination.parent.is_dir():
        raise ValueError("Backup destination directory does not exist")
    if destination.exists():
        raise ValueError("Backup destination already exists")
    # Publish only a verified database. The sibling stays on the same volume for
    # the final rename and is removed on exceptions.
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile(
        dir=destination.parent, prefix=".indus-backup-", suffix=".sqlite3", delete=False,
    ) as temporary:
        pending = Path(temporary.name)
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
            with closing(sqlite3.connect(pending)) as snapshot:
                original.backup(snapshot)
                if snapshot.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise ValueError("Backup integrity check failed")
        # A hard link does not replace an existing path. Backup and temporary
        # file are siblings on the same filesystem.
        os.link(pending, destination)
    finally:
        pending.unlink(missing_ok=True)
