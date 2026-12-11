"""Offline passphrase-protected integration credential storage."""

import getpass
import json
import logging
from pathlib import Path
import re
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException, Request

from indus.maintenance import publish
from indus.owner_access import OwnerAccess, ask_new_passphrase, derive

AAD = b"INDUS AI OS vault v1"
NAME = re.compile(r"INDUS_INTEGRATION_[A-Z0-9_]{1,100}")
LOGGER = logging.getLogger(__name__)


class RuntimeVault:
    def __init__(self, path: Path, credentials: dict[str, str] | None):
        self.configured = path.exists() or credentials is not None
        self._entries = credentials

    @property
    def unlocked(self):
        return self._entries is not None

    def get(self, key: str):
        entries = self._entries
        return entries.get(key) if entries is not None else None

    def lock(self):
        self._entries = None

    def install(self, app, owner: OwnerAccess):
        @app.get("/api/security/vault")
        async def status(request: Request):
            if not owner.enabled or not owner.authenticated(request):
                raise HTTPException(403, "Owner authentication is required to access the vault")
            return {"configured": self.configured, "unlocked": self.unlocked}

        @app.post("/api/security/vault/lock", status_code=204)
        async def lock(request: Request):
            if not owner.enabled or not owner.authenticated(request):
                raise HTTPException(403, "Owner authentication is required to lock the vault")
            self.lock()
            LOGGER.info("owner_vault_locked")


def open_vault(path: Path, passphrase: str) -> dict[str, str]:
    try:
        with path.open("rb") as source:
            envelope = source.read(300_001)
        if len(envelope) > 300_000:
            raise ValueError
        record = json.loads(envelope)
        salt, nonce = bytes.fromhex(record["salt"]), bytes.fromhex(record["nonce"])
        if len(salt) != 16 or len(nonce) != 12:
            raise ValueError
        plaintext = AESGCM(derive(passphrase, salt)).decrypt(nonce, bytes.fromhex(record["data"]), AAD)
        entries = json.loads(plaintext)
        if not isinstance(entries, dict) or len(entries) > 32 or any(
            not NAME.fullmatch(key) or not isinstance(value, str) or not 1 <= len(value) <= 4096
            for key, value in entries.items()
        ):
            raise ValueError
        return entries
    except (InvalidTag, ValueError, KeyError, TypeError) as error:
        raise ValueError("Vault passphrase is wrong or the vault is invalid") from error


def save_vault(path: Path, passphrase: str, entries: dict[str, str]):
    if len(entries) > 32:
        raise ValueError("The vault supports up to 32 entries")
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    ciphertext = AESGCM(derive(passphrase, salt)).encrypt(
        nonce, json.dumps(entries, separators=(",", ":")).encode("ascii"), AAD,
    )
    record = {"salt": salt.hex(), "nonce": nonce.hex(), "data": ciphertext.hex()}
    payload = json.dumps(record).encode("ascii")
    if len(payload) > 300_000:
        raise ValueError("The encrypted vault exceeds the storage limit")
    publish(path, payload)


def configure_secret(path: Path, name: str):
    if not NAME.fullmatch(name):
        raise ValueError("Use an approved INDUS_INTEGRATION_ credential name")
    exists = path.exists()
    passphrase = getpass.getpass("Vault passphrase: ") if exists else ask_new_passphrase("Vault")
    entries = open_vault(path, passphrase) if exists else {}
    value = getpass.getpass("Integration credential: ")
    if not 1 <= len(value) <= 4096 or not value.isascii() or any(character.isspace() for character in value):
        raise ValueError("Invalid integration credential format")
    entries[name] = value
    save_vault(path, passphrase, entries)
