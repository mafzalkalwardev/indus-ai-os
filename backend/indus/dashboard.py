"""Same-origin dashboard and owner-local runtime inventory."""

from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from indus.config import RuntimeConfig, load_model_policy
from indus.hardware import probe, resource_budget
from indus.inference.manifest import load_manifest


def install_dashboard(app: FastAPI, home: Path, config: RuntimeConfig):
    @app.get("/api/hardware")
    def hardware():
        profile = probe(config.data_path(home))
        policy = load_model_policy(home)
        return {"profile": asdict(profile), "budget": asdict(resource_budget(profile, policy))}

    @app.get("/api/models")
    def models():
        try:
            manifest = load_manifest(home)
        except ValueError:
            raise HTTPException(503, "Model manifest is invalid") from None
        inventory = []
        for model in manifest.models:
            try:
                artifact = (home / model.artifact).resolve()
                ram = model.estimated_ram(artifact)
            except (OSError, RuntimeError, ValueError):
                ram = None
            inventory.append({"id": model.id, "context_tokens": model.context_tokens, "estimated_ram": ram})
        return inventory

    @app.get("/api/runtime")
    def runtime():
        return {
            "bind": config.bind,
            "port": config.port,
            "memory": "SQLite",
            "network_tools_enabled": config.network_tools_enabled,
            "external_publish_enabled": config.external_publish_enabled,
            "self_update_auto_activate": config.self_update_auto_activate,
            "voice_microphone_default": config.voice_microphone_default,
        }

    web_root = home / "frontend" / "dist"
    if not (web_root / "index.html").is_file():
        web_root = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    has_build = (web_root / "index.html").is_file() and (web_root / "assets").is_dir()
    if has_build:
        app.mount("/assets", StaticFiles(directory=web_root / "assets"), name="dashboard-assets")

    @app.get("/", include_in_schema=False)
    def dashboard():
        index = web_root / "index.html"
        if not has_build:
            raise HTTPException(404, "Dashboard build missing. Run npm run build in frontend.")
        return FileResponse(index, headers={
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; "
                                       "media-src 'self' blob:; frame-ancestors 'none'; "
                                       "base-uri 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff",
        })
