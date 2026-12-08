"""Run a memory-gated Windows smoke against pinned llama.cpp artifacts."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import zipfile

import httpx
from fastapi.testclient import TestClient

from indus.config import load_model_policy
from indus.hardware import probe, resource_budget
from indus.inference import InferenceError, ModelManager
from indus.inference.llama import LlamaServer, _lines
from indus.inference.manifest import Manifest, Model
from indus.main import create_app

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "runtime-data" / "order-004"
RUNTIME_SHA = "0517f097a8aceadc76eb1cadb30029adbfcd4ab0fc401defcdb7191f7f07208b"
MODELS = {
    False: ("stories260K.gguf", 1_185_376, "047bf46455a544931cff6fef14d7910154c56afbc23ab1c5e56a72e69912c04b", 256),
    True: ("qwen2.5-0.5b-instruct-q4_k_m.gguf", 491_400_032,
           "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db", 8192),
}
CONTEXT = 512
OVERHEAD = 256 * 1024**2


def check_budget(required):
    profile = probe(ROOT)
    policy = load_model_policy(ROOT)
    if policy.minimum_host_reserve_gib < 2:
        raise RuntimeError("The host reserve must be at least 2 GiB")
    budget = resource_budget(profile, policy)
    evidence = {"available_ram_bytes": profile.available_ram_bytes,
                "budget_bytes": budget.ram_bytes, "required_bytes": required}
    print(json.dumps({"preflight": evidence}), flush=True)
    if (budget.ram_bytes or 0) < required or not budget.max_parallel:
        raise RuntimeError("Insufficient measured RAM with the existing host reserve")
    if (profile.storage_free_bytes or 0) < 10 * 1024**3:
        raise RuntimeError("Project storage must have at least 10 GiB free")
    return profile, budget


def verified(path, expected):
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != expected:
            raise RuntimeError(f"SHA-256 mismatch for {path.name}")
    return path


def dashboard_api(model, root):
    home = root / "dashboard"
    (home / "config").mkdir(parents=True)
    (home / "config" / "models.json").write_text(Manifest(models=[model]).model_dump_json(), encoding="utf-8")
    options = {"base_url": "http://127.0.0.1:8765"}
    path = "/api/projects/local/conversations"
    with TestClient(create_app(home), **options) as client:
        client.get("/").raise_for_status()
        assert any(item["id"] == model.id for item in client.get("/api/models").json())
        created = client.post(path, json={"title": "Live smoke", "model": model.id}).raise_for_status().json()
        path += "/" + created["id"]
        data = client.post(path + "/stream", json={
            "message": "Say hello." if model.chat_template == "qwen2.5" else "Once upon a time",
            "max_tokens": 24,
        }).raise_for_status().text
        if "event: delta" not in data or "event: done" not in data:
            raise RuntimeError("Dashboard chat API failed: " + data[-500:])
        saved = client.get(path).raise_for_status().json()
    with TestClient(create_app(home), **options) as client:
        persisted = client.get(path).raise_for_status().json()
        if saved != persisted or [item["role"] for item in persisted["messages"]] != ["user", "assistant"]:
            raise RuntimeError("Dashboard conversation did not persist after reopening")
    print(json.dumps({"dashboard_asgi_chat_and_persistence": "passed",
                      "assistant_text": persisted["messages"][-1]["content"]}), flush=True)


async def exercise(model, artifact, process, started, qwen):
    async with httpx.AsyncClient(trust_env=False, timeout=10) as client:
        server = LlamaServer(client, model, artifact)
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError("llama-server exited before becoming ready")
            try:
                if await server.health():
                    break
            except (httpx.HTTPError, ValueError, KeyError):
                pass
            await asyncio.sleep(.1)
        else:
            raise RuntimeError("llama-server readiness timed out")
        startup = time.perf_counter() - started
        await server.probe()
        after, budget = check_budget(model.estimated_ram(artifact))
        manager = ModelManager(ROOT, Manifest(models=[model]), budget, CONTEXT)
        prompt = "Once upon a time"
        tokens = await server.request("POST", "/tokenize", json={"content": prompt, "add_special": True})
        if not tokens["tokens"]:
            raise RuntimeError("Tokenizer returned no tokens")
        start = time.perf_counter()
        first = None
        timing = {}
        async with client.stream("POST", model.endpoint + "/completion",
                                 json={"prompt": tokens["tokens"], "n_predict": 16, "stream": True}) as response:
            response.raise_for_status()
            async for line in _lines(response):
                if line.startswith(b"data:"):
                    event = json.loads(line[5:])
                    if event.get("content") and first is None:
                        first = time.perf_counter() - start
                    if event.get("stop") is True:
                        timing = event.get("timings", {})
                        break
        async with asyncio.timeout(30):
            stream = manager.stream(prompt, 64)
            try:
                await anext(stream)
            finally:
                await stream.aclose()
            result = "".join([chunk async for chunk in manager.stream(prompt, 16)])
        if first is None or not result.strip() or not timing.get("predicted_n"):
            raise RuntimeError("No real generation metrics or text were returned")
        print(json.dumps({"startup_seconds": startup, "first_token_seconds": first,
                          "tokens_per_second": timing.get("predicted_per_second"),
                          "available_after_start": after.available_ram_bytes, "completion": result,
                          "model_bytes": artifact.stat().st_size, "cancel_and_reuse": "passed"}), flush=True)
        if qwen:
            for messages in (
                [{"role": "user", "content": "What is 3 plus 4?"}],
                [{"role": "user", "content": "My name is Maya."},
                 {"role": "assistant", "content": "Hello Maya."},
                 {"role": "user", "content": "What is my name?"}],
                [{"role": "user", "content": "Summarize: A storm closed the bridge until Friday."}],
            ):
                response = await server.request("POST", "/v1/chat/completions",
                                                json={"model": model.id, "messages": messages, "max_tokens": 32})
                print(json.dumps({"qwen_native_chat": response["choices"][0]["message"]["content"]}), flush=True)
        return manager


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qwen", action="store_true")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("This smoke uses the pinned Windows x64 CPU release")
    name, size, sha, kv = MODELS[args.qwen]
    before, _ = check_budget(size + CONTEXT * kv + OVERHEAD)
    archive = verified(FILES / "runtime.zip", RUNTIME_SHA)
    artifact = verified(FILES / name, sha)
    with TemporaryDirectory(prefix="indus-live-") as folder:
        root = Path(folder)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(root)
        executable, = root.rglob("llama-server.exe")
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        model = Model(id=artifact.stem, artifact=str(artifact), endpoint=f"http://127.0.0.1:{port}",
                      context_tokens=CONTEXT, kv_bytes_per_token=kv, runtime_overhead_bytes=OVERHEAD,
                      chat_template="qwen2.5" if args.qwen else "plain")
        started = time.perf_counter()
        with (root / "server.log").open("w+", encoding="utf-8") as log:
            process = subprocess.Popen(
                [str(executable), "-m", str(artifact), "--alias", model.id, "--host", "127.0.0.1",
                 "--port", str(port), "-ngl", "0", "--parallel", "1", "-c", str(CONTEXT),
                 "-t", "2", "-b", "64", "-ub", "64", "--no-webui"],
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
            try:
                manager = asyncio.run(exercise(model, artifact, process, started, args.qwen))
                dashboard_api(model, root)
                print(json.dumps({"available_before_start": before.available_ram_bytes}), flush=True)
            except Exception:
                log.seek(0, 2)
                log.seek(max(0, log.tell() - 4096))
                print(log.read(), file=sys.stderr)
                raise
            finally:
                if process.poll() is None:
                    try:
                        process.send_signal(signal.CTRL_BREAK_EVENT)
                        process.wait(8)
                    except (OSError, subprocess.TimeoutExpired):
                        print("Graceful shutdown unverified; terminating the smoke process.", file=sys.stderr)
                        process.kill()
                        process.wait(5)
                    else:
                        print(json.dumps({"shutdown_exit_code": process.returncode}), flush=True)

        async def failure():
            try:
                await anext(manager.stream("Once upon a time", 16))
            except InferenceError:
                print(json.dumps({"stopped_backend": "rejected"}), flush=True)
            else:
                raise RuntimeError("Stopped backend unexpectedly produced tokens")
        asyncio.run(failure())


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        sys.exit(str(error))
