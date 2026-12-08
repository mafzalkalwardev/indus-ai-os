"""Loopback API and command-line entry point."""

import argparse
import asyncio
from contextlib import aclosing
from dataclasses import asdict
import getpass
import json
from pathlib import Path
import sqlite3
import sys

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import uvicorn

from indus.chat import build_manager, install_chat
from indus.config import RuntimeConfig, load_config, load_model_policy, resolve_home
from indus.dashboard import install_dashboard
from indus.hardware import probe, resource_budget
from indus.inference import InferenceError, MAX_PROMPT_BYTES, ModelManager
from indus.inference.manifest import load_manifest
from indus.integrations_api import install_integrations
from indus.knowledge import KnowledgeIndex
from indus.knowledge_api import install_knowledge
from indus.lifecycle import backup_memory, runtime_lock
from indus.maintenance_api import install_maintenance
from indus.media import MediaStudio
from indus.media_api import install_media
from indus.memory import MemoryStore
from indus.owner_access import OwnerAccess, configure_owner
from indus.tasks import TaskQueue
from indus.tasks_api import install_tasks
from indus.tools_api import install_tools
from indus.voice import install_voice, system_speech
from indus.vault import configure_secret, open_vault


def create_app(home: Path | None = None, config: RuntimeConfig | None = None, *,
               voice_factory=system_speech, speaker_provider=None, embedding_provider=None,
               integration_transport=None, media_studio=None, credentials=None,
               **chat_options) -> FastAPI:
    queue = None
    if home is not None:
        config = config or load_config(home)
        data_path = config.data_path(home)
        store = MemoryStore(data_path / "memory.sqlite3")
        queue = TaskQueue(store, data_path, config.max_task_retries)
        owner = OwnerAccess(data_path)
    app = FastAPI(title="INDUS AI OS", lifespan=queue.lifespan if queue else None)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    if home is not None:
        inference_slot = asyncio.Lock()
        install_chat(app, home, config, store, **chat_options, slot=inference_slot)
        install_voice(app, store, voice_factory(), speaker_provider)
        install_dashboard(app, home, config)
        install_tools(app, home, config.data_path(home))
        install_tasks(app, queue, owner, inference_slot,
                      lambda: chat_options.get("manager_factory", build_manager)(home, config))
        install_knowledge(app, home, config, KnowledgeIndex(store, embedding_provider))
        install_integrations(app, home, config, store, integration_transport, credentials)
        install_media(app, media_studio or MediaStudio())
        install_maintenance(app, data_path)
        owner.install(app)

        @app.middleware("http")
        async def local_owner_boundary(request: Request, call_next):
            host = request.headers.get("host")
            bind = f"[{config.bind}]" if ":" in config.bind else config.bind
            if host not in {bind, f"{bind}:{config.port}"}:
                return JSONResponse({"detail": "Invalid host"}, status_code=400)
            origin = request.headers.get("origin")
            if origin is not None and origin != f"http://{host}":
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
                                            "initialize-owner", "vault-set"),
                        nargs="?", default="serve")
    parser.add_argument("--max-tokens", type=int, default=128, help="Output limit for infer")
    parser.add_argument("--backup-to", type=Path, help="New file for an offline SQLite backup")
    parser.add_argument("--secret-name", help="Approved integration credential name for vault-set")
    args = parser.parse_args()
    if (args.command == "backup") != (args.backup_to is not None):
        parser.error("Use backup with --backup-to")
    if (args.command == "vault-set") != (args.secret_name is not None):
        parser.error("Use vault-set with --secret-name")
    try:
        home = resolve_home(args.home)
        config = load_config(home)
        if args.command in {"serve", "prepare", "backup", "initialize-owner", "vault-set"}:
            data_path = config.data_path(home)
            with runtime_lock(data_path):
                if args.command == "serve":
                    vault = data_path / "credential-vault.json"
                    credentials = None
                    if vault.exists():
                        if not OwnerAccess(data_path).enabled:
                            raise ValueError("Initialize owner authentication before unlocking the vault")
                        require_terminal()
                        credentials = open_vault(vault, getpass.getpass("Vault passphrase: "))
                    uvicorn.run(create_app(home, config, credentials=credentials), host=config.bind, port=config.port,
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
