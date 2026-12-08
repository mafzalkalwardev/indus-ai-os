"""Same-origin dashboard and owner-local runtime inventory."""

from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
import httpx
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from indus.config import RuntimeConfig, load_model_policy
from indus.hardware import probe, resource_budget
from indus.inference.manifest import load_manifest
from indus.inference.llama import BackendError, LlamaServer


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
        policy = load_model_policy(home)
        budget = resource_budget(probe(config.data_path(home)), policy)
        inventory = []
        for model in manifest.models:
            model = model.model_copy(update={"context_tokens": min(model.context_tokens, policy.default_context_tokens)})
            try:
                artifact = (home / model.artifact).resolve()
                ram = model.estimated_ram(artifact)
            except (OSError, RuntimeError, ValueError):
                ram = None
            fits = ram is not None and budget.max_parallel > 0 and ram <= (budget.ram_bytes or 0)
            inventory.append({"id": model.id, "context_tokens": model.context_tokens,
                              "estimated_ram": ram, "available_budget": budget.ram_bytes, "fits": fits,
                              "suggested": fits and model.chat_template != "plain"
                              and not any(item["suggested"] for item in inventory),
                              "license": model.license, "chat_template": model.chat_template,
                              "download_bytes": model.download.size_bytes if model.download else None,
                              "download_enabled": bool(config.network_tools_enabled and model.download
                                                       and model.sha256 and model.license)})
        return inventory

    @app.get("/api/models/{identifier}/health")
    async def model_health(identifier: str):
        try:
            model = next((item for item in load_manifest(home).models if item.id == identifier), None)
        except ValueError:
            raise HTTPException(503, "Model manifest is invalid") from None
        if model is None:
            raise HTTPException(404, "Model not configured")
        try:
            artifact = (home / model.artifact).resolve()
            model.estimated_ram(artifact)
            async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=2) as client:
                await LlamaServer(client, model, artifact).probe()
        except (BackendError, httpx.HTTPError, OSError, ValueError, TypeError, KeyError):
            return {"verified": False}
        return {"verified": True}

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

    web_root = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if not (web_root / "index.html").is_file():
        web_root = home / "frontend" / "dist"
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
