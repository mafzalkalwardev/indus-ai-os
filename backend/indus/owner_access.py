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
SETUP_PATH = "/api/auth/setup"
SETUP_SECONDS = 600


def derive(passphrase: str, salt: bytes):
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=2**15, r=8, p=1,
                          maxmem=64 * 1024**2, dklen=32)


def ask_new_passphrase(label):
    first = getpass.getpass(f"{label} passphrase (12–128 characters): ")
    if not 12 <= len(first) <= 128 or first != getpass.getpass("Repeat passphrase: "):
        raise ValueError("Passphrase length or confirmation is invalid")
    return first


def write_verifier(data: Path, passphrase: str):
    target = data / "owner-auth.json"
    if target.exists():
        raise ValueError("Owner authentication is already initialized")
    salt = secrets.token_bytes(16)
    verifier = derive(passphrase, salt)
    publish(target, json.dumps({"salt": salt.hex(), "verifier": verifier.hex()}).encode("ascii"))
    return salt, verifier


def configure_owner(data: Path):
    if OwnerAccess(data).enabled:
        raise ValueError("Owner authentication is already initialized")
    write_verifier(data, ask_new_passphrase("Owner"))


async def request_data(request: Request, limit: int, message: str):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(400, message)
        body.extend(chunk)
    try:
        data = json.loads(body)
    except ValueError:
        raise HTTPException(400, message) from None
    if not isinstance(data, dict):
        raise HTTPException(400, message)
    return data


class OwnerAccess:
    def __init__(self, data: Path, setup_digest: bytes | None = None):
        self.data = data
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
        if self.enabled and setup_digest is not None:
            raise ValueError("Owner authentication is already initialized")
        self.setup_digest = setup_digest
        self.setup_until = time.monotonic() + SETUP_SECONDS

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
        return (path in PUBLIC or path.startswith("/assets/") or self.authenticated(request)
                or (not self.enabled and self.setup_digest is None)
                or (self.setup_digest is not None and path == SETUP_PATH))

    def install(self, app):
        @app.get("/api/auth/status")
        async def status(request: Request):
            result = {"required": self.enabled, "authenticated": self.authenticated(request)}
            if self.setup_digest is not None:
                result["setup"] = "ready" if time.monotonic() < self.setup_until else "expired"
            return result

        @app.post(SETUP_PATH, status_code=204)
        async def setup(request: Request):
            if self.setup_digest is None:
                raise HTTPException(409, "Start the runtime in owner setup mode")
            message = "Invalid owner setup request"
            data = await request_data(request, 4096, message)
            token, password = data.get("token"), data.get("password")
            if (not isinstance(token, str) or len(token) != 43 or not token.isascii()
                    or not isinstance(password, str) or not 12 <= len(password) <= 128
                    or data.get("confirmation") != password):
                raise HTTPException(400, message)
            try:
                password.encode("utf-8")
            except UnicodeError:
                raise HTTPException(400, message) from None
            async with self.lock:
                if self.setup_digest is None or time.monotonic() >= self.setup_until or not hmac.compare_digest(
                    hashlib.sha256(token.encode("ascii")).digest(), self.setup_digest
                ):
                    raise HTTPException(403, "Owner setup code is invalid or expired")
                try:
                    self.salt, self.verifier = await run_in_threadpool(write_verifier, self.data, password)
                except (OSError, ValueError):
                    raise HTTPException(503, "Owner verifier could not be saved") from None
                self.setup_digest = None
                LOGGER.info("owner_setup_completed")

        @app.post("/api/auth/login")
        async def login(request: Request):
            if not self.enabled:
                raise HTTPException(409, "Initialize owner authentication offline first")
            if self.lock.locked() or time.monotonic() < self.retry_at:
                raise HTTPException(429, "Wait before retrying")
            data = await request_data(request, 2048, "Invalid login request")
            try:
                password = data["password"]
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
