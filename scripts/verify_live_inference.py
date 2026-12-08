"""Run a memory-gated Windows smoke against pinned llama.cpp artifacts."""

import argparse
import asyncio
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import secrets
import signal
import socket
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
import time
import zipfile

import httpx

from indus.config import load_model_policy
from indus.hardware import probe, resource_budget
from indus.inference import InferenceError, ModelManager, qwen_prompt
from indus.inference.llama import LlamaServer, _lines
from indus.inference.manifest import Manifest, Model

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "runtime-data" / "order-004"
RUNTIME_SHA = "0517f097a8aceadc76eb1cadb30029adbfcd4ab0fc401defcdb7191f7f07208b"
RUNTIME_URL = ("https://github.com/ggml-org/llama.cpp/releases/download/b13074/"
               "llama-b13074-bin-win-cpu-x64.zip")
WEIGHT_URLS = {
    False: ("https://huggingface.co/ggml-org/tiny-llamas/resolve/"
            "def3e2dd70df35ecbf6403ea347de4c5977220c1/"),
    True: ("https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/"
           "9217f5db79a29953eb74d5343926648285ec7e67/"),
}
MODELS = {
    False: ("stories260K.gguf", 1_185_376, "047bf46455a544931cff6fef14d7910154c56afbc23ab1c5e56a72e69912c04b", 256),
    True: ("qwen2.5-0.5b-instruct-q4_k_m.gguf", 491_400_032,
           "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db", 8192),
}
OVERHEAD = 256 * 1024**2
SMOKE_KEY = "INDUS_LLAMA_SMOKE_KEY"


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


def stage_pinned(path, url, size, digest):
    if path.is_file():
        return verified(path, digest)
    path.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(path.parent).free - size < 10 * 1024**3:
        raise RuntimeError("The authorized download needs additional space above the 10 GiB floor")
    temporary = None
    deadline = time.monotonic() + 600
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".download-", delete=False) as output:
            temporary = Path(output.name)
            received = reported = 0
            with httpx.Client(trust_env=False, follow_redirects=True, timeout=30, max_redirects=5) as client:
                with client.stream("GET", url) as response:
                    response.raise_for_status()
                    if any(item.url.scheme != "https" for item in [*response.history, response]):
                        raise RuntimeError("Authorized download used a non-HTTPS redirect")
                    for chunk in response.iter_bytes(chunk_size=256 * 1024):
                        received += len(chunk)
                        if received > size or time.monotonic() > deadline:
                            raise RuntimeError("Authorized download exceeded its size or time limit")
                        output.write(chunk)
                        if received - reported >= 8 * 1024**2 or received == size:
                            print(json.dumps({"download": path.name, "bytes": received, "total": size}), flush=True)
                            reported = received
            if received != size:
                raise RuntimeError("Authorized download returned an unexpected size")
        verified(temporary, digest)
        temporary.rename(path)
        return path
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def windows_process_memory(pid):
    class Counters(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (field, ctypes.c_size_t) for field in (
                "peak_working_set", "working_set", "peak_paged_pool", "paged_pool",
                "peak_nonpaged_pool", "nonpaged_pool", "pagefile", "peak_pagefile",
            )
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    query = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    query.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    query.restype = wintypes.BOOL
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        counters = Counters()
        counters.size = ctypes.sizeof(counters)
        if not query(handle, ctypes.byref(counters), counters.size):
            raise ctypes.WinError(ctypes.get_last_error())
        return {"working_set_bytes": counters.working_set, "peak_working_set_bytes": counters.peak_working_set}
    finally:
        kernel.CloseHandle(handle)


def dashboard_api(model, root):
    from fastapi.testclient import TestClient
    from indus.main import create_app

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
        manager = ModelManager(ROOT, Manifest(models=[model]), budget, model.context_tokens)
        prompt = "Say hello and introduce yourself." if qwen else "Once upon a time"
        options = {"chat": ([], prompt)} if qwen else {}
        tokens = await server.request("POST", "/tokenize", json={
            "content": qwen_prompt([], prompt) if qwen else prompt,
            "add_special": not qwen, "parse_special": qwen,
        })
        if not tokens["tokens"]:
            raise RuntimeError("Tokenizer returned no tokens")
        start = time.perf_counter()
        first = None
        timing = {}
        async with client.stream("POST", model.endpoint + "/completion",
                                 headers=server.headers(),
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
            stream = manager.stream(prompt, 64, **options)
            try:
                await anext(stream)
            finally:
                await stream.aclose()
            result = "".join([chunk async for chunk in manager.stream(prompt, 16, **options)])
        if first is None or not result.strip() or not timing.get("predicted_n"):
            raise RuntimeError("No real generation metrics or text were returned")
        print(json.dumps({"startup_seconds": startup, "first_token_seconds": first,
                          "tokens_per_second": timing.get("predicted_per_second"),
                          "available_after_start": after.available_ram_bytes, "completion": result,
                          **windows_process_memory(process.pid),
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
    context = 512 if args.qwen else 128
    before, _ = check_budget(size + context * kv + OVERHEAD)
    archive = stage_pinned(FILES / "runtime.zip", RUNTIME_URL, 25_641_752, RUNTIME_SHA)
    artifact = stage_pinned(FILES / name, WEIGHT_URLS[args.qwen] + name, size, sha)
    with TemporaryDirectory(prefix="indus-live-", dir=FILES) as folder:
        root = Path(folder)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(root)
        executable, = root.rglob("llama-server.exe")
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        model = Model(id=artifact.stem, artifact=str(artifact), endpoint=f"http://127.0.0.1:{port}",
                      context_tokens=context, kv_bytes_per_token=kv, runtime_overhead_bytes=OVERHEAD,
                      chat_template="qwen2.5" if args.qwen else "plain", backend_key_env=SMOKE_KEY)
        token = secrets.token_urlsafe(32)
        os.environ[SMOKE_KEY] = token
        started = time.perf_counter()
        with (root / "server.log").open("w+", encoding="utf-8") as log:
            process = subprocess.Popen(
                [str(executable), "-m", str(artifact), "--alias", model.id, "--host", "127.0.0.1",
                 "--port", str(port), "-ngl", "0", "--parallel", "1", "-c", str(context),
                 "-t", "2", "-b", "64", "-ub", "64", "--no-ui", "--no-webui-mcp-proxy",
                 "--cors-origins", "localhost", "--no-cors-credentials", "--no-agent"],
                env={**os.environ, "LLAMA_API_KEY": token},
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
                print(log.read().replace(token, "[redacted]"), file=sys.stderr)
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
    except (OSError, RuntimeError, ValueError, httpx.HTTPError) as error:
        sys.exit(str(error))
