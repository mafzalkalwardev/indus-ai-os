"""Loopback API and command-line entry point."""

import argparse
from pathlib import Path

from fastapi import FastAPI
import uvicorn

from indus.config import load_config, resolve_home


def create_app() -> FastAPI:
    app = FastAPI(title="INDUS AI OS")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the local INDUS AI OS API")
    parser.add_argument("--home", type=Path)
    args = parser.parse_args()
    try:
        config = load_config(resolve_home(args.home))
    except ValueError as error:
        parser.error(str(error))
    uvicorn.run(create_app(), host=config.bind, port=config.port)
