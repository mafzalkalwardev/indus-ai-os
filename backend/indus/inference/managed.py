"""Owner-managed CPU backend for an explicitly pinned local runtime."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import secrets
import socket
import sys
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from indus.config import load_model_policy
from indus.hardware import GIB, probe, resource_budget
from indus.inference import InferenceError, ModelManager
from indus.inference.llama import BackendError, LlamaServer
from indus.inference.manifest import Manifest, Model, load_manifest

MIN_DISK_BYTES = 10 * GIB
HEALTH_INTERVAL = 5
HELP_LIMIT = 256 * 1024
DISTINCT_FLAGS = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*\b")
PINNED_GUARDS = ("--no-ui", "--no-webui-mcp-proxy", "--cors-origins", "localhost",
                 "--no-cors-credentials", "--no-agent")


class RuntimePin(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    executable: str = Field(min_length=1, max_length=1024)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    threads: int = Field(default=2, ge=1, le=8)
    profile: Literal["pinned", "discover"] = "pinned"


@dataclass
class Running:
    process: asyncio.subprocess.Process
    model: Model
    artifact: Path
    key: str
    verified: bool = False


def verify_digest(path: Path, expected: str | None):
    if expected is None:
        raise InferenceError("An owner-approved checksum is required")
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != expected:
            raise InferenceError("Pinned inference artifact failed its checksum")


def compatibility_guards(help_text: str):
    flags = set(DISTINCT_FLAGS.findall(help_text))
    ui = next((flag for flag in ("--no-ui", "--no-webui") if flag in flags), None)
    proxy = next((flag for flag in ("--no-ui-mcp-proxy", "--no-webui-mcp-proxy") if flag in flags), None)
    required = {"--cors-origins", "--no-cors-credentials", "--no-agent"}
    if ui is None or proxy is None or not required <= flags or "LLAMA_API_KEY" not in help_text:
        raise InferenceError("Pinned backend does not advertise the required local API safeguards")
    return ui, proxy, "--cors-origins", "localhost", "--no-cors-credentials", "--no-agent"


async def probe_cli(executable: Path, env: dict[str, str]):
    process = await asyncio.create_subprocess_exec(
        str(executable), "--help", stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env,
    )
    try:
        async with asyncio.timeout(5):
            try:
                await process.stdout.readexactly(HELP_LIMIT)
            except asyncio.IncompleteReadError as complete:
                if await process.wait() != 0:
                    raise InferenceError("Pinned backend CLI help failed")
                return compatibility_guards(complete.partial.decode("utf-8", errors="replace"))
            raise InferenceError("Pinned backend CLI help exceeded its output limit")
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.communicate()


class ManagedEngine:
    def __init__(self, home: Path, data: Path):
        self.home = home
        self.data = data
        self.active: Running | None = None
        self.monitor: asyncio.Task | None = None

    def budget(self, required: int):
        policy = load_model_policy(self.home)
        if policy.minimum_host_reserve_gib < 2:
            raise InferenceError("Managed inference requires a host reserve of at least 2 GiB")
        profile = probe(self.data)
        budget = resource_budget(profile, policy)
        if (profile.storage_free_bytes or 0) < MIN_DISK_BYTES:
            raise InferenceError("Managed inference requires at least 10 GiB of free storage")
        if not budget.max_parallel or required > (budget.ram_bytes or 0):
            raise InferenceError(f"Model requires {required} bytes; current inference budget is {budget.ram_bytes or 0} bytes")
        return policy, budget

    def prepare(self, identifier: str | None, *, check_budget: bool = True, tried: frozenset[str] = frozenset()):
        with (self.home / "config" / "model-runtime.json").open("rb") as source:
            pin = RuntimePin.model_validate_json(source.read(4097))
        executable = (self.home / pin.executable).resolve(strict=True)
        if executable.name.lower() != ("llama-server.exe" if sys.platform == "win32" else "llama-server"):
            raise InferenceError("The pinned runtime must be a llama-server executable")
        if not executable.is_relative_to(self.data.resolve()):
            raise InferenceError("Place the pinned runtime inside the configured runtime storage")
        reasons = []
        context_limit = load_model_policy(self.home).default_context_tokens
        for model in load_manifest(self.home).models:
            if model.id in tried:
                continue
            if identifier is not None and identifier != model.id:
                continue
            if model.chat_template == "plain":
                reasons.append("technical models are limited to the standalone smoke")
                continue
            model = model.model_copy(update={"context_tokens": min(model.context_tokens, context_limit)})
            try:
                artifact = (self.home / model.artifact).resolve(strict=True)
                approved_roots = (self.data.resolve(), (self.home / "models").resolve())
                if not any(artifact.is_relative_to(root) for root in approved_roots):
                    reasons.append("model artifact is outside approved storage")
                    continue
                required = model.estimated_ram(artifact)
                if check_budget:
                    self.budget(required)
                verify_digest(artifact, model.sha256)
            except (OSError, ValueError, InferenceError) as error:
                reasons.append(str(error) if isinstance(error, InferenceError) else "unavailable GGUF artifact")
                continue
            verify_digest(executable, pin.sha256)
            return executable, pin, artifact, model
        raise InferenceError("; ".join(dict.fromkeys(reasons)) or "No registered conversational model matches")

    async def start(self, identifier: str | None):
        if self.active is not None:
            if self.active.process.returncode is None:
                raise InferenceError("Stop the active managed model before switching")
            await self.stop()
        if identifier is not None:
            await self.launch(*await asyncio.to_thread(self.prepare, identifier))
            return
        tried = set()
        last_error = None
        # Allow one fallback on low-memory hosts. Each candidate has to
        # pass admission using a fresh memory measurement.
        for _ in range(2):
            try:
                candidate = await asyncio.to_thread(self.prepare, None, tried=frozenset(tried))
            except InferenceError:
                if last_error is None:
                    raise
                break
            try:
                await self.launch(*candidate)
                return
            except (InferenceError, OSError, BackendError, TimeoutError) as error:
                if self.active is not None:
                    raise
                last_error = error
                tried.add(candidate[3].id)
        raise last_error

    async def switch(self, identifier: str):
        previous = self.active
        if previous is None or previous.process.returncode is not None:
            await self.start(identifier)
            return
        if previous.model.id == identifier:
            return
        # Verify files first. Admit the new model only after releasing the
        # old process's memory, with the same reserve used for a cold start.
        executable, pin, artifact, model = await asyncio.to_thread(self.prepare, identifier, check_budget=False)
        await self.stop()
        try:
            await asyncio.to_thread(self.budget, model.estimated_ram(artifact))
            await self.launch(executable, pin, artifact, model)
        except (InferenceError, OSError, ValueError, BackendError, TimeoutError) as error:
            try:
                await self.start(previous.model.id)
            except (InferenceError, OSError, ValueError, BackendError, TimeoutError):
                raise InferenceError("Model switch failed and the previous model could not be restored") from None
            raise InferenceError("Model switch failed. The previous model was restored.") from error

    async def launch(self, executable: Path, pin: RuntimePin, artifact: Path, model: Model):
        env = {k: v for k, v in os.environ.items()
               if k.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TMP", "TEMP", "LD_LIBRARY_PATH"}}
        guards = await probe_cli(executable, env) if pin.profile == "discover" else PINNED_GUARDS
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        model = model.model_copy(update={"endpoint": f"http://127.0.0.1:{port}"})
        key = secrets.token_urlsafe(32)
        args = [
            str(executable), "-m", str(artifact), "--alias", model.id, "--host", "127.0.0.1",
            "--port", str(port), "-ngl", "0", "--parallel", "1", "-c", str(model.context_tokens),
            "-t", str(pin.threads), "-b", "64", "-ub", "64", *guards,
        ]
        # Start a pipe guardian. Closing the pipe, including on parent exit,
        # asks the guardian to shut down the exact child it launched.
        env["LLAMA_API_KEY"] = key
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-I", str(Path(__file__).with_name("guardian.py")), *args,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL, env=env,
        )
        self.active = Running(process, model, artifact, key)
        try:
            async with asyncio.timeout(25), httpx.AsyncClient(trust_env=False, timeout=2) as client:
                server = LlamaServer(client, model, artifact, key)
                while process.returncode is None:
                    try:
                        await server.probe()
                    except (httpx.HTTPError, BackendError, ValueError, TypeError, KeyError):
                        await asyncio.sleep(.2)
                        continue
                    break
                else:
                    raise InferenceError("Pinned backend exited before its identity could be verified")
            await asyncio.to_thread(self.budget, model.estimated_ram(artifact))
            running = self.active
            running.verified = True
            self.monitor = asyncio.create_task(self.watch_health(running))
        except BaseException:
            await self.stop()
            raise

    async def stop(self):
        if self.monitor is not None:
            self.monitor.cancel()
            with suppress(asyncio.CancelledError):
                await self.monitor
            self.monitor = None
        running = self.active
        if running is not None:
            running.process.stdin.close()
            await asyncio.wait_for(running.process.wait(), timeout=16)
            self.active = None

    def manager(self):
        running = self.active
        if running is None or running.process.returncode is not None:
            return None
        policy, budget = self.budget(running.model.estimated_ram(running.artifact))
        return ModelManager(self.home, Manifest(models=[running.model]), budget, policy.default_context_tokens,
                            backend_key=running.key)

    async def watch_health(self, running: Running):
        while running.process.returncode is None:
            await asyncio.sleep(HEALTH_INTERVAL)
            if running.process.returncode is not None:
                break
            try:
                async with httpx.AsyncClient(trust_env=False, timeout=2) as client:
                    await LlamaServer(client, running.model, running.artifact, running.key).probe()
                running.verified = True
            except (httpx.HTTPError, BackendError, ValueError, TypeError, KeyError):
                running.verified = False
        running.verified = False

    async def status(self):
        running = self.active
        if running is None:
            return {"model": None, "verified": False}
        return {"model": running.model.id, "verified": running.verified and running.process.returncode is None}
