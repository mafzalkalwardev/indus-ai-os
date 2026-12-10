"""Loopback API and command-line entry point."""

import argparse
import asyncio
from contextlib import aclosing, asynccontextmanager
from dataclasses import asdict
import getpass
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import sqlite3
import sys

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.requests import ClientDisconnect
import uvicorn

from indus.approvals_api import install_approvals
from indus.chat import build_manager, install_chat
from indus.config import RuntimeConfig, load_config, load_model_policy, resolve_home
from indus.context_api import install_context
from indus.context_memory import ContextMemory
from indus.dashboard import install_dashboard
from indus.developer import DeveloperWorkspace
from indus.developer_api import install_developer
from indus.encrypted_backup import encrypt_backup, restore_backup
from indus.goals import GoalEngine
from indus.goals_api import install_goals
from indus.hardware import probe, resource_budget
from indus.inference import InferenceError, MAX_PROMPT_BYTES, ModelManager
from indus.inference.gguf import inspect_gguf
from indus.inference.manifest import Manifest, Model, load_manifest
from indus.inference.managed import ManagedEngine, verify_digest
from indus.inference.llama import BackendError
from indus.inference.transfers import ModelTransfers, model_destination
from indus.integrations_api import install_integrations
from indus.knowledge import KnowledgeIndex
from indus.knowledge_api import install_knowledge
from indus.lifecycle import backup_memory, runtime_lock
from indus.maintenance_api import install_maintenance
from indus.maintenance import publish
from indus.media import MediaStudio
from indus.media_api import install_media
from indus.memory import MemoryStore
from indus.owner_access import OwnerAccess, ask_new_passphrase, configure_owner
from indus.tasks import TaskQueue
from indus.tasks_api import install_tasks
from indus.tools_api import install_tools
from indus.voice import install_voice, system_speech
from indus.vault import RuntimeVault, configure_secret, open_vault


class ModelStart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._-]{1,128}$")


MODEL_IMPORT_LIMIT = 16 * 1024**3
MODEL_IMPORT_RESERVE = 10 * 1024**3


def create_app(home: Path | None = None, config: RuntimeConfig | None = None, *,
               voice_factory=system_speech, speaker_provider=None, embedding_provider=None,
               integration_transport=None, media_studio=None, credentials=None, model_transfer_options=None,
               owner_setup_digest: bytes | None = None,
               **chat_options) -> FastAPI:
    queue = None
    allowed_projects = None
    if home is not None:
        config = config or load_config(home)
        if config.allowed_projects is not None:
            allowed_projects = frozenset(config.allowed_projects)
        project_filter = None if allowed_projects is None else json.dumps(sorted(allowed_projects))
        data_path = config.data_path(home)
        store = MemoryStore(data_path / "memory.sqlite3")
        queue = TaskQueue(store, data_path, config.max_task_retries, project_filter=project_filter)
        queue.goals = GoalEngine(store, queue.registry, config.max_task_retries, project_filter=project_filter)
        owner = OwnerAccess(data_path, owner_setup_digest)
        vault = RuntimeVault(data_path / "credential-vault.json", credentials)
        engine = ManagedEngine(home, data_path)
        transfers = ModelTransfers(home, data_path, **(model_transfer_options or {}))

    @asynccontextmanager
    async def managed_lifespan(app):
        try:
            async with queue.lifespan(app):
                yield
        finally:
            vault.lock()
            await transfers.stop()
            await engine.stop()

    async def require_allowed_project(request: Request):
        project = request.path_params.get("project")
        if allowed_projects is not None and project is not None and project not in allowed_projects:
            raise HTTPException(403, "Project access is disabled in this runtime")

    app = FastAPI(title="INDUS AI OS", lifespan=managed_lifespan if queue else None,
                  dependencies=[Depends(require_allowed_project)])

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    if home is not None:
        inference_slot = asyncio.Lock()
        model_import_slot = asyncio.Lock()
        app.state.model_import_slot = model_import_slot
        default_factory = chat_options.get("manager_factory", build_manager)

        def model_factory(model_home, model_config):
            return engine.manager() or default_factory(model_home, model_config)

        chat_options["manager_factory"] = model_factory
        context_memory = ContextMemory(store)
        install_chat(app, home, config, store, **chat_options, slot=inference_slot,
                     context_memory=context_memory if owner.enabled or owner_setup_digest is not None else None)
        install_context(app, context_memory, owner)
        install_voice(app, store, voice_factory(), speaker_provider)
        install_dashboard(app, home, config)
        install_tools(app, home, data_path, owner)
        install_tasks(app, queue, owner, inference_slot, lambda: model_factory(home, config))
        install_goals(app, queue.goals, owner, inference_slot, lambda: model_factory(home, config),
                      context_memory=context_memory)
        install_developer(app, DeveloperWorkspace(store), owner, inference_slot,
                          lambda: model_factory(home, config))
        install_knowledge(app, home, config, KnowledgeIndex(store, embedding_provider),
                          project_filter=project_filter)
        install_integrations(app, home, config, store, integration_transport, vault if vault.configured else None)
        install_approvals(app, store, owner)
        install_media(app, media_studio or MediaStudio())
        install_maintenance(app, data_path)
        owner.install(app)
        vault.install(app, owner)

        @app.get("/api/model-runtime")
        async def managed_status():
            return await engine.status()

        @app.get("/api/model-transfers")
        async def transfer_status():
            return transfers.status

        @app.post("/api/models/import", status_code=201)
        async def model_import(request: Request):
            if model_import_slot.locked():
                raise HTTPException(409, "Another model import is already in progress")
            async with model_import_slot:
                return await register_local_model(request)

        async def register_local_model(request: Request):
            if not owner.enabled:
                raise HTTPException(403, "Model import requires owner authentication")
            model_id = request.headers.get("x-indus-model-id", "")
            license_name = request.headers.get("x-indus-model-license", "").strip()
            provenance = request.headers.get("x-indus-model-provenance", "").strip()
            template = request.headers.get("x-indus-model-template", "plain")
            try:
                context_tokens = int(request.headers.get("x-indus-model-context", "512"))
                kv_bytes = int(request.headers.get("x-indus-model-kv-bytes", "256"))
                model = Model(id=model_id, artifact=f"models/{model_id}.gguf",
                              endpoint="http://127.0.0.1:8080", context_tokens=context_tokens,
                              kv_bytes_per_token=kv_bytes, runtime_overhead_bytes=256 * 1024**2,
                              chat_template=template, license=license_name, provenance=provenance)
                if not license_name or not provenance:
                    raise ValueError("License and provenance are required")
            except (ValueError, TypeError):
                raise HTTPException(422, "Model ID, context, KV estimate, template, license, or provenance is invalid") from None
            home_root = home.resolve()
            config_dir = home / "config"
            models_dir = home / "models"
            for directory in (config_dir, models_dir):
                if (directory.is_symlink() or directory.is_junction()
                        or (directory.exists() and not directory.resolve().is_relative_to(home_root))):
                    raise HTTPException(409, "Model storage directories must remain inside the portable home")
            models_dir.mkdir(parents=True, exist_ok=True)
            manifest_path = config_dir / "models.json"
            if manifest_path.is_symlink() or manifest_path.is_junction():
                raise HTTPException(409, "Model manifest must not be a symlink or junction")
            try:
                manifest = load_manifest(home)
            except ValueError:
                raise HTTPException(503, "Model manifest is invalid") from None
            if len(manifest.models) >= 32 or any(item.id == model.id for item in manifest.models):
                raise HTTPException(409, "Model ID already exists or the registry is full")
            destination = models_dir / f"{model.id}.gguf"
            if destination.exists():
                raise HTTPException(409, "A file with this model ID already exists")
            declared = request.headers.get("content-length")
            if declared is not None:
                try:
                    if int(declared) < 4 or int(declared) > MODEL_IMPORT_LIMIT:
                        raise ValueError
                except ValueError:
                    raise HTTPException(413, "Model import must be between 4 bytes and 16 GiB") from None
            if shutil.disk_usage(home).free < MODEL_IMPORT_RESERVE + 4:
                raise HTTPException(507, "Model import would leave less than 10 GiB free")
            temporary = models_dir / f".{model.id}.{secrets.token_hex(8)}.gguf"
            digest = hashlib.sha256()
            size = 0
            try:
                with temporary.open("xb") as output:
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > MODEL_IMPORT_LIMIT:
                            raise HTTPException(413, "Model import exceeds the 16 GiB limit")
                        if shutil.disk_usage(home).free - len(chunk) < MODEL_IMPORT_RESERVE:
                            raise HTTPException(507, "Model import stopped to preserve 10 GiB free")
                        digest.update(chunk)
                        output.write(chunk)
                if size < 4 or (declared is not None and size != int(declared)):
                    raise HTTPException(400, "Model upload was empty or incomplete")
                metadata = inspect_gguf(temporary)
                model = model.model_copy(update={"sha256": digest.hexdigest()})
                model.estimated_ram(temporary)
                temporary.replace(destination)
                try:
                    publish(home / "config" / "models.json",
                            Manifest(models=[*manifest.models, model]).model_dump_json(indent=2).encode("utf-8"))
                except Exception:
                    destination.unlink(missing_ok=True)
                    raise
            except HTTPException:
                temporary.unlink(missing_ok=True)
                raise
            except asyncio.CancelledError:
                temporary.unlink(missing_ok=True)
                raise
            except ClientDisconnect:
                temporary.unlink(missing_ok=True)
                raise HTTPException(400, "Model upload was disconnected") from None
            except (OSError, ValueError) as error:
                temporary.unlink(missing_ok=True)
                raise HTTPException(422, f"Model import rejected: {error}") from None
            return {"id": model.id, "sha256": model.sha256, "bytes": size,
                    "estimated_ram": model.estimated_ram(destination), "metadata": metadata}

        @app.post("/api/model-transfers/start", status_code=202)
        async def transfer_start(data: ModelStart):
            if not owner.enabled or not config.network_tools_enabled:
                raise HTTPException(403, "Model downloads require owner authentication and enabled network tools")
            try:
                model = next((item for item in load_manifest(home).models if item.id == data.model), None)
            except ValueError:
                raise HTTPException(503, "Model manifest is invalid") from None
            if model is None:
                raise HTTPException(404, "Model not configured")
            try:
                return transfers.start(model)
            except InferenceError as error:
                raise HTTPException(409, str(error)) from None
            except ValueError:
                raise HTTPException(409, "Model source is invalid") from None

        @app.post("/api/model-transfers/cancel")
        async def transfer_cancel():
            if not owner.enabled:
                raise HTTPException(403, "Model downloads require owner authentication")
            return await transfers.stop()

        @app.post("/api/model-runtime/start")
        @app.post("/api/model-runtime/switch")
        async def managed_start(data: ModelStart, request: Request):
            if not owner.enabled:
                raise HTTPException(403, "Initialize owner authentication before managing model processes")
            if inference_slot.locked():
                raise HTTPException(409, "Inference or a model operation is already in progress")
            async with inference_slot:
                try:
                    if request.url.path.endswith("/switch"):
                        if data.model is None:
                            raise InferenceError("Select a model to switch to")
                        await engine.switch(data.model)
                    else:
                        await engine.start(data.model)
                except InferenceError as error:
                    raise HTTPException(409, str(error)) from None
                except (OSError, ValueError, BackendError, TimeoutError):
                    raise HTTPException(503, "Pinned model runtime is unavailable or failed startup") from None
                return await engine.status()

        @app.post("/api/model-runtime/stop")
        async def managed_stop():
            if not owner.enabled:
                raise HTTPException(403, "Initialize owner authentication before managing model processes")
            if inference_slot.locked():
                raise HTTPException(409, "Cancel active inference before stopping the backend")
            async with inference_slot:
                await engine.stop()
                return await engine.status()

        @app.middleware("http")
        async def local_owner_boundary(request: Request, call_next):
            host = request.headers.get("host")
            bind = f"[{config.bind}]" if ":" in config.bind else config.bind
            if host not in {bind, f"{bind}:{config.port}"}:
                return JSONResponse({"detail": "Invalid host"}, status_code=400)
            origin = request.headers.get("origin")
            if (origin is not None and origin != f"http://{host}") or (
                request.method not in {"GET", "HEAD", "OPTIONS"}
                and request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}
            ):
                return JSONResponse({"detail": "Cross-origin requests are disabled"}, status_code=403)
            if not owner.permits(request):
                return JSONResponse({"detail": "Owner authentication required"}, status_code=401,
                                    headers={"Cache-Control": "no-store"})
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response

    return app


async def write_completion(manager: ModelManager, prompt: str, max_tokens: int) -> None:
    async with aclosing(manager.stream(prompt, max_tokens)) as stream:
        async for text in stream:
            print(text, end="", flush=True)
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the local INDUS AI OS API")
    parser.add_argument("--home", type=Path)
    parser.add_argument("command", choices=("serve", "hardware", "infer", "prepare", "backup",
                                            "initialize-owner", "vault-set", "inspect-gguf", "register-model",
                                            "backup-encrypted", "restore-encrypted"),
                        nargs="?", default="serve")
    parser.add_argument("--max-tokens", type=int, default=128, help="Output limit for infer")
    parser.add_argument("--backup-to", type=Path, help="New file for an offline SQLite backup")
    parser.add_argument("--secret-name", help="Approved integration credential name for vault-set")
    parser.add_argument("--gguf", type=Path, help="Local model to inspect")
    parser.add_argument("--model-record", type=Path, help="Owner-reviewed JSON model record")
    parser.add_argument("--owner-setup", action="store_true", help="Enable one-time owner setup in the dashboard")
    parser.add_argument("--backup-from", type=Path, help="Encrypted backup to restore into a new home")
    args = parser.parse_args()
    if (args.command in {"backup", "backup-encrypted"}) != (args.backup_to is not None):
        parser.error("Use backup or backup-encrypted with --backup-to")
    if (args.command == "restore-encrypted") != (args.backup_from is not None):
        parser.error("Use restore-encrypted with --backup-from")
    if (args.command == "vault-set") != (args.secret_name is not None):
        parser.error("Use vault-set with --secret-name")
    if (args.command == "inspect-gguf") != (args.gguf is not None):
        parser.error("Use inspect-gguf with --gguf")
    if (args.command == "register-model") != (args.model_record is not None):
        parser.error("Use register-model with --model-record")
    if args.owner_setup and args.command != "serve":
        parser.error("Use --owner-setup with serve")
    try:
        if args.command == "inspect-gguf":
            print(json.dumps(inspect_gguf(args.gguf), indent=2))
            return
        home = resolve_home(args.home)
        config = load_config(home)
        if args.command in {"backup-encrypted", "restore-encrypted"}:
            require_terminal()
            data_path = config.data_path(home)
            with runtime_lock(data_path):
                database = data_path / "memory.sqlite3"
                if args.command == "backup-encrypted":
                    encrypt_backup(database, args.backup_to, ask_new_passphrase("Backup"))
                    print("Encrypted SQLite backup created")
                else:
                    restore_backup(args.backup_from, database, getpass.getpass("Backup passphrase: "))
                    print("Encrypted SQLite backup authenticated and restored")
            return
        if args.command == "register-model":
            data = config.data_path(home)
            with runtime_lock(data):
                with args.model_record.open("rb") as source:
                    record = source.read(16_385)
                if len(record) > 16_384:
                    raise ValueError("Model registration record exceeds 16 KiB")
                try:
                    model = Model.model_validate_json(record)
                except ValueError:
                    raise InferenceError("The model registration record is invalid") from None
                if not model.license:
                    raise ValueError("A reviewed model license is required")
                registered = load_manifest(home).models
                if len(registered) >= 32 or any(item.id == model.id for item in registered):
                    raise InferenceError("Model ID already registered or inventory is full")
                manifest = Manifest(models=[*registered, model])
                path = model_destination(home, data, model)
                metadata = inspect_gguf(path)
                verify_digest(path, model.sha256)
                publish(home / "config/models.json", manifest.model_dump_json(indent=2).encode("utf-8"))
                print(json.dumps({"id": model.id, **metadata}, indent=2))
            return
        if args.command in {"serve", "prepare", "backup", "initialize-owner", "vault-set"}:
            data_path = config.data_path(home)
            with runtime_lock(data_path):
                if args.command == "serve":
                    vault = data_path / "credential-vault.json"
                    credentials = None
                    if args.owner_setup:
                        require_terminal()
                        if not sys.stderr.isatty():
                            raise ValueError("Owner setup must display its code in a local terminal")
                        if OwnerAccess(data_path).enabled:
                            raise ValueError("Owner authentication is already initialized")
                    setup_code = secrets.token_urlsafe(32) if args.owner_setup else None
                    if vault.exists():
                        if not OwnerAccess(data_path).enabled:
                            raise ValueError("Initialize owner authentication before unlocking the vault")
                        require_terminal()
                        credentials = open_vault(vault, getpass.getpass("Vault passphrase: "))
                    setup_digest = hashlib.sha256(setup_code.encode("ascii")).digest() if setup_code else None
                    app = create_app(home, config, credentials=credentials, owner_setup_digest=setup_digest)
                    if setup_code is not None:
                        print(f"Owner setup code (expires in 10 minutes): {setup_code}", file=sys.stderr, flush=True)
                    del credentials, setup_code
                    uvicorn.run(app, host=config.bind, port=config.port,
                                proxy_headers=False, access_log=False, timeout_graceful_shutdown=10)
                elif args.command == "prepare":
                    MemoryStore(data_path / "memory.sqlite3")
                    print("Conversation storage is ready")
                elif args.command == "initialize-owner":
                    require_terminal()
                    configure_owner(data_path)
                elif args.command == "vault-set":
                    require_terminal()
                    if not OwnerAccess(data_path).enabled:
                        raise ValueError("Initialize owner authentication before configuring the vault")
                    configure_secret(data_path / "credential-vault.json", args.secret_name)
                else:
                    backup_memory(data_path / "memory.sqlite3", args.backup_to)
                    print("Conversation backup verified")
            return

        policy = load_model_policy(home)
        profile = probe(config.data_path(home))
        budget = resource_budget(profile, policy)
        if args.command == "hardware":
            print(json.dumps({"profile": asdict(profile), "budget": asdict(budget)}, indent=2))
            return

        manifest = load_manifest(home)
        if not manifest.models:
            raise InferenceError("No models configured in config/models.json")
        data = sys.stdin.buffer.read(MAX_PROMPT_BYTES + 1)
        if len(data) > MAX_PROMPT_BYTES:
            raise InferenceError("Prompt is too large")
        prompt = data.decode("utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        manager = ModelManager(home, manifest, budget, policy.default_context_tokens)
        asyncio.run(write_completion(manager, prompt, args.max_tokens))
    except KeyboardInterrupt:
        parser.exit(130, "Interrupted\n")
    except InferenceError as error:
        parser.exit(1, f"{error}\n")
    except UnicodeError:
        parser.error("Prompt must be UTF-8")
    except (OSError, sqlite3.Error) as error:
        parser.exit(1, f"Runtime storage operation failed ({type(error).__name__})\n")
    except ValueError as error:
        parser.error(str(error))


def require_terminal():
    if not sys.stdin.isatty():
        raise ValueError("An interactive terminal is required for secret input")
