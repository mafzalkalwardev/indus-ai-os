"""Loopback API and command-line entry point."""

import argparse
import asyncio
from contextlib import aclosing
from dataclasses import asdict
import json
from pathlib import Path
import sys

from fastapi import FastAPI
import uvicorn

from indus.config import load_config, load_model_policy, resolve_home
from indus.hardware import probe, resource_budget
from indus.inference import InferenceError, MAX_PROMPT_BYTES, ModelManager
from indus.inference.manifest import load_manifest


def create_app() -> FastAPI:
    app = FastAPI(title="INDUS AI OS")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


async def write_completion(manager: ModelManager, prompt: str, max_tokens: int) -> None:
    async with aclosing(manager.stream(prompt, max_tokens)) as stream:
        async for text in stream:
            print(text, end="", flush=True)
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the local INDUS AI OS API")
    parser.add_argument("--home", type=Path)
    parser.add_argument("command", choices=("serve", "hardware", "infer"), nargs="?", default="serve")
    parser.add_argument("--max-tokens", type=int, default=128, help="Output limit for infer")
    args = parser.parse_args()
    try:
        home = resolve_home(args.home)
        config = load_config(home)
        if args.command == "serve":
            uvicorn.run(create_app(), host=config.bind, port=config.port)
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
        parser.exit(130, "Inference cancelled\n")
    except InferenceError as error:
        parser.exit(1, f"{error}\n")
    except UnicodeError:
        parser.error("Prompt must be UTF-8")
    except ValueError as error:
        parser.error(str(error))
