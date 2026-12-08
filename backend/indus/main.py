"""Loopback API and command-line entry point."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from fastapi import FastAPI
import uvicorn

from indus.config import load_config, resolve_home
from indus.hardware import probe, resource_budget


def create_app() -> FastAPI:
    app = FastAPI(title="INDUS AI OS")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the local INDUS AI OS API")
    parser.add_argument("--home", type=Path)
    parser.add_argument("command", choices=("serve", "hardware"), nargs="?", default="serve")
    args = parser.parse_args()
    try:
        home = resolve_home(args.home)
        config = load_config(home)
        if args.command == "hardware":
            profile = probe(config.data_path(home))
            budget = resource_budget(profile, home)
            print(json.dumps({"profile": asdict(profile), "budget": asdict(budget)}, indent=2))
            return
    except ValueError as error:
        parser.error(str(error))
    uvicorn.run(create_app(), host=config.bind, port=config.port)
