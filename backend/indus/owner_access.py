"""Explicit owner authentication for the loopback API."""

import asyncio
import getpass
import hashlib
import hmac
import json
import logging
from pathlib import Path
import secrets
import time

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from indus.maintenance import publish

LOGGER = logging.getLogger(__name__)
PUBLIC = {"/", "/health", "/api/auth/status", "/api/auth/login"}


def derive(passphrase: str, salt: bytes):
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=2**15, r=8, p=1,
                          maxmem=64 * 1024**2, dklen=32)


def ask_new_passphrase(label):
    first = getpass.getpass(f"{label} passphrase (12–128 characters): ")
    if not 12 <= len(first) <= 128 or first != getpass.getpass("Repeat passphrase: "):
        raise ValueError("Passphrase length or confirmation is invalid")
    return first


def configure_owner(data: Path):
    target = data / "owner-auth.json"
    if target.exists():
        raise ValueError("Owner authentication is already initialized")
    salt = secrets.token_bytes(16)
    verifier = derive(ask_new_passphrase("Owner"), salt)
    publish(target, json.dumps({"salt": salt.hex(), "verifier": verifier.hex()}).encode("ascii"))


class OwnerAccess:
    def __init__(self, data: Path):
        self.verifier = None
        self.salt = None
        try:
            with (data / "owner-auth.json").open("rb") as source:
                envelope = source.read(513)
        except FileNotFoundError:
            pass
        else:
            try:
                record = json.loads(envelope)
                self.salt = bytes.fromhex(record["salt"])
                self.verifier = bytes.fromhex(record["verifier"])
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError("Invalid owner authentication record") from error
            if len(envelope) > 512 or len(self.salt) != 16 or len(self.verifier) != 32:
                raise ValueError("Invalid owner authentication record")
        self.digest = None
        self.expires = self.idle_until = self.retry_at = 0.0
        self.failures = 0
        self.lock = asyncio.Lock()

    @property
    def enabled(self):
        return self.verifier is not None

    def session(self, request: Request):
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        now = time.monotonic()
        if (self.digest is None or scheme.lower() != "bearer" or len(token) != 43 or not token.isascii()
                or now >= min(self.expires, self.idle_until)):
            return None
        if not hmac.compare_digest(hashlib.sha256(token.encode("ascii")).digest(), self.digest):
            return None
        self.idle_until = now + 1800
        return self.digest

    def authenticated(self, request: Request):
        return self.session(request) is not None

    def permits(self, request: Request):
        path = request.url.path
        return (not self.enabled or path in PUBLIC or path.startswith("/assets/") or self.authenticated(request))

    def install(self, app):
        @app.get("/api/auth/status")
        async def status(request: Request):
            return {"required": self.enabled, "authenticated": self.authenticated(request)}

        @app.post("/api/auth/login")
        async def login(request: Request):
            if not self.enabled:
                raise HTTPException(409, "Initialize owner authentication offline first")
            if self.lock.locked() or time.monotonic() < self.retry_at:
                raise HTTPException(429, "Wait before retrying")
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > 2048:
                    raise HTTPException(400, "Invalid login request")
                body.extend(chunk)
            try:
                password = json.loads(body)["password"]
                if not isinstance(password, str) or not 12 <= len(password) <= 128:
                    raise ValueError
                password.encode("utf-8")
            except (ValueError, KeyError, TypeError):
                raise HTTPException(400, "Invalid login request") from None
            if self.lock.locked() or time.monotonic() < self.retry_at:
                raise HTTPException(429, "Wait before retrying")
            async with self.lock:
                candidate = await run_in_threadpool(derive, password, self.salt)
                if not hmac.compare_digest(candidate, self.verifier):
                    self.failures += 1
                    self.retry_at = time.monotonic() + min(2 ** min(self.failures, 5), 30)
                    LOGGER.warning("owner_login_rejected")
                    raise HTTPException(401, "Invalid owner passphrase")
                self.retry_at = 0.0
                self.failures = 0
                token = secrets.token_urlsafe(32)
                self.digest = hashlib.sha256(token.encode("ascii")).digest()
                now = time.monotonic()
                self.expires, self.idle_until = now + 28800, now + 1800
                LOGGER.info("owner_session_opened")
                return {"token": token}

        @app.post("/api/auth/logout", status_code=204)
        async def logout(request: Request):
            if self.authenticated(request):
                self.digest = None
                LOGGER.info("owner_session_revoked")
