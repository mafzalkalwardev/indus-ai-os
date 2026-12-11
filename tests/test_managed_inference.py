import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from indus.hardware import GIB, ResourceBudget
from indus.inference import InferenceError
from indus.inference.managed import ManagedEngine, Running, compatibility_guards
from indus.inference.llama import BackendError
from indus.inference.manifest import Manifest, Model
from indus.config import ModelPolicy
from indus.main import create_app


def fixture(tmp_path):
    data = tmp_path / "runtime-data"
    config = tmp_path / "config"
    data.mkdir()
    config.mkdir()
    executable = data / ("llama-server.exe" if sys.platform == "win32" else "llama-server")
    executable.write_bytes(b"test executable")
    artifact = data / "model.gguf"
    artifact.write_bytes(b"GGUF test artifact")
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    (config / "model-runtime.json").write_text(json.dumps({
        "executable": str(executable), "sha256": digest(executable),
    }))
    model = Model(id="local", artifact=str(artifact), endpoint="http://127.0.0.1:8080",
                  context_tokens=512, kv_bytes_per_token=256, runtime_overhead_bytes=256 * 1024**2,
                  sha256=digest(artifact), chat_template="qwen2.5")
    (config / "models.json").write_text(Manifest(models=[model]).model_dump_json())
    return ManagedEngine(tmp_path, data), artifact


def test_pinned_start_and_failed_post_start_budget_close_guardian(tmp_path, monkeypatch):
    engine, _ = fixture(tmp_path)
    checks = []

    def budget(required):
        checks.append(required)
        if len(checks) == 2:
            raise InferenceError("Budget fell after startup")
        return ModelPolicy(), ResourceBudget(GIB, 20 * GIB, 1)

    class Process:
        returncode = None
        stdin = None

        def close(self):
            self.returncode = 0

        async def wait(self):
            assert self.returncode == 0

    process = Process()
    process.stdin = process

    async def launch(*args, **options):
        assert options["env"]["LLAMA_API_KEY"] not in args
        assert args[args.index("--host") + 1] == "127.0.0.1"
        assert args[args.index("--parallel") + 1] == "1"
        return process

    async def identity(server):
        assert server.headers()["Authorization"].startswith("Bearer ")

    monkeypatch.setattr(engine, "budget", budget)
    monkeypatch.setattr("indus.inference.managed.asyncio.create_subprocess_exec", launch)
    monkeypatch.setattr("indus.inference.managed.LlamaServer.probe", identity)
    with pytest.raises(InferenceError, match="fell after startup"):
        asyncio.run(engine.start(None))
    assert checks[0] == checks[1]
    assert process.returncode == 0 and engine.active is None


def test_prepare_rejects_tampered_weights(tmp_path, monkeypatch):
    engine, artifact = fixture(tmp_path)
    monkeypatch.setattr(engine, "budget", lambda _: None)
    artifact.write_bytes(b"GGUF different file")
    with pytest.raises(InferenceError, match="checksum"):
        engine.prepare(None)


def test_prepare_rejects_model_artifact_outside_approved_storage(tmp_path, monkeypatch):
    engine, _ = fixture(tmp_path)
    outside = tmp_path / "private.gguf"
    outside.write_bytes(b"GGUF private fixture")
    digest = hashlib.sha256(outside.read_bytes()).hexdigest()
    manifest_path = tmp_path / "config/models.json"
    model = Manifest.model_validate_json(manifest_path.read_bytes()).models[0]
    model = model.model_copy(update={"artifact": outside.name, "sha256": digest})
    manifest_path.write_text(Manifest(models=[model]).model_dump_json())
    monkeypatch.setattr(engine, "budget", lambda _: None)

    with pytest.raises(InferenceError, match="outside approved storage"):
        engine.prepare(None)


def test_prepare_accepts_model_artifact_under_portable_models_directory(tmp_path, monkeypatch):
    engine, _ = fixture(tmp_path)
    models = tmp_path / "models"
    models.mkdir()
    artifact = models / "conversation.gguf"
    artifact.write_bytes(b"GGUF approved fixture")
    manifest_path = tmp_path / "config/models.json"
    model = Manifest.model_validate_json(manifest_path.read_bytes()).models[0]
    model = model.model_copy(update={
        "artifact": "models/conversation.gguf",
        "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
    })
    manifest_path.write_text(Manifest(models=[model]).model_dump_json())
    monkeypatch.setattr(engine, "budget", lambda _: None)

    _, _, selected_artifact, selected_model = engine.prepare(None)

    assert selected_artifact == artifact.resolve()
    assert selected_model.id == model.id


def test_discovered_cli_keeps_all_guardrails():
    common = "--cors-origins --no-cors-credentials --no-agent (env: LLAMA_API_KEY)"
    assert compatibility_guards("--no-webui --no-webui-mcp-proxy " + common)[:2] == (
        "--no-webui", "--no-webui-mcp-proxy",
    )
    assert compatibility_guards("--no-ui --no-ui-mcp-proxy " + common)[:2] == (
        "--no-ui", "--no-ui-mcp-proxy",
    )
    with pytest.raises(InferenceError, match="safeguards"):
        compatibility_guards("--no-ui --no-ui-mcp-proxy " + common.replace("--no-agent", "--no-agent-extra"))


def test_automatic_start_retries_once_and_explicit_start_never_substitutes(tmp_path, monkeypatch):
    engine, artifact = fixture(tmp_path)
    manifest_path = tmp_path / "config/models.json"
    model = Manifest.model_validate_json(manifest_path.read_bytes()).models[0]
    fallback = model.model_copy(update={"id": "fallback"})
    manifest_path.write_text(Manifest(models=[model, fallback]).model_dump_json())
    launches = []
    monkeypatch.setattr(engine, "budget", lambda _: None)

    async def launch(_executable, _pin, _artifact, candidate):
        launches.append(candidate.id)
        if candidate.id == model.id:
            raise InferenceError("Fixture startup failure")

    monkeypatch.setattr(engine, "launch", launch)
    asyncio.run(engine.start(None))
    assert launches == [model.id, fallback.id]
    launches.clear()
    with pytest.raises(InferenceError, match="Fixture startup failure"):
        asyncio.run(engine.start(model.id))
    assert launches == [model.id]


def test_dashboard_recommends_conversation_using_managed_context_limit(tmp_path, monkeypatch):
    _, artifact = fixture(tmp_path)
    manifest_path = tmp_path / "config/models.json"
    model = Manifest.model_validate_json(manifest_path.read_bytes()).models[0]
    technical = model.model_copy(update={"id": "technical", "chat_template": "plain"})
    manifest_path.write_text(Manifest(models=[technical, model]).model_dump_json())
    monkeypatch.setattr("indus.dashboard.load_model_policy", lambda _: ModelPolicy(default_context_tokens=128))
    required = artifact.stat().st_size + 128 * model.kv_bytes_per_token + model.runtime_overhead_bytes
    monkeypatch.setattr("indus.dashboard.resource_budget", lambda *_: ResourceBudget(required, 20 * GIB, 1))
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        rows = client.get("/api/models").json()
    assert rows[0]["fits"] and not rows[0]["suggested"]
    assert rows[1]["suggested"] and rows[1]["estimated_ram"] == required


def test_switch_validates_before_stop_and_restores_on_failed_admission(tmp_path, monkeypatch):
    engine, artifact = fixture(tmp_path)
    manifest_path = tmp_path / "config/models.json"
    original = Manifest.model_validate_json(manifest_path.read_bytes()).models[0]
    replacement = original.model_copy(update={"id": "replacement"})
    manifest_path.write_text(Manifest(models=[original, replacement]).model_dump_json())
    events = []

    async def stop():
        events.append("stop")
        engine.active = None

    def budget(_):
        assert engine.active is None
        events.append("budget")
        if events == ["stop", "budget"]:
            raise InferenceError("Insufficient memory")

    async def launch(_executable, _pin, path, model):
        assert path == artifact
        events.append(model.id)
        engine.active = SimpleNamespace(model=model, process=SimpleNamespace(returncode=None))

    monkeypatch.setattr(engine, "stop", stop)
    monkeypatch.setattr(engine, "budget", budget)
    monkeypatch.setattr(engine, "launch", launch)
    engine.active = SimpleNamespace(model=original, process=SimpleNamespace(returncode=None))
    with pytest.raises(InferenceError, match="No registered"):
        asyncio.run(engine.switch("unknown"))
    assert events == []
    with pytest.raises(InferenceError, match="previous model was restored"):
        asyncio.run(engine.switch(replacement.id))
    assert events == ["stop", "budget", "budget", "local"]
    asyncio.run(engine.switch(replacement.id))
    assert events[-3:] == ["stop", "budget", "replacement"]


def test_guardian_exits_after_owner_pipe_closes():
    path = Path(__file__).resolve().parents[1] / "backend/indus/inference/guardian.py"
    process = subprocess.Popen([sys.executable, str(path), sys.executable, "-c",
                                "import time; time.sleep(60)"], stdin=subprocess.PIPE)
    try:
        process.communicate(b"", timeout=15)
        assert process.poll() is not None
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(5)


def test_health_monitor_reports_failure_and_recovery_without_status_requests(tmp_path, monkeypatch):
    engine, artifact = fixture(tmp_path)
    model = Manifest.model_validate_json((tmp_path / "config/models.json").read_bytes()).models[0]
    monkeypatch.setattr("indus.inference.managed.HEALTH_INTERVAL", 0)

    async def run():
        failed, recovered = asyncio.Event(), asyncio.Event()
        retry = asyncio.Event()

        async def probe(_):
            if not failed.is_set():
                failed.set()
                raise BackendError("Fixture outage")
            await retry.wait()
            recovered.set()

        monkeypatch.setattr("indus.inference.managed.LlamaServer.probe", probe)
        process = SimpleNamespace(returncode=None)
        process.stdin = SimpleNamespace(close=lambda: setattr(process, "returncode", 0))

        async def wait():
            return process.returncode

        process.wait = wait
        engine.active = Running(process, model, artifact, "fixture", verified=True)
        engine.monitor = asyncio.create_task(engine.watch_health(engine.active))
        try:
            await asyncio.wait_for(failed.wait(), 2)
            assert not (await engine.status())["verified"]
            retry.set()
            await asyncio.wait_for(recovered.wait(), 2)
            assert (await engine.status())["verified"]
        finally:
            await engine.stop()
        assert engine.monitor is None and engine.active is None

    asyncio.run(run())
