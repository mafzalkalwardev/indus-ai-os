import asyncio
import hashlib
import time

from fastapi.testclient import TestClient
import httpx
import pytest

from indus.config import RuntimeConfig
from indus.inference import InferenceError
from indus.inference.manifest import DownloadSource, Manifest, Model
from indus.inference.transfers import CHUNK, transfer
from indus.main import create_app
from indus.owner_access import configure_owner


BASE = "/api/model-transfers"
MODEL_BYTES = b"GGUF" + b"a" * CHUNK + b"b" * CHUNK


def manifest_for(tmp_path):
    model = Model(
        id="fixture", artifact="runtime-data/models/fixture.gguf", endpoint="http://127.0.0.1:8080",
        context_tokens=32, kv_bytes_per_token=1, runtime_overhead_bytes=256 * 1024**2,
        chat_template="qwen2.5", license="Fixture license", sha256=hashlib.sha256(MODEL_BYTES).hexdigest(),
        download=DownloadSource(url="https://models.example.invalid/fixture", size_bytes=len(MODEL_BYTES),
                                redirect_hosts=["cdn.example.invalid"]),
    )
    (tmp_path / "config").mkdir()
    (tmp_path / "config/models.json").write_text(Manifest(models=[model]).model_dump_json(), encoding="utf-8")
    return model


class Body(httpx.AsyncByteStream):
    def __init__(self, payload, pause=False):
        self.payload = payload
        self.pause = pause

    async def __aiter__(self):
        yield self.payload
        if self.pause:
            await asyncio.Event().wait()


async def public_dns(_host):
    return ["93.184.215.14"]


def wait_for(client, predicate):
    for _ in range(100):
        status = client.get(BASE).json()
        if predicate(status):
            return status
        time.sleep(.02)
    pytest.fail(f"Transfer did not reach expected state: {status}")


def test_owner_cancellation_and_resume_across_runtime_restart(tmp_path, monkeypatch):
    monkeypatch.setattr("indus.inference.transfers.storage_check", lambda *_: None)
    password = "Disposable model transfer fixture"
    monkeypatch.setattr("indus.owner_access.getpass.getpass", lambda _: password)
    configure_owner(tmp_path / "runtime-data")
    model = manifest_for(tmp_path)
    artifact = tmp_path / model.artifact
    requests = []

    async def origin(request):
        host = request.headers["host"]
        assert request.url.host == "93.184.215.14"
        assert request.extensions["sni_hostname"] == host
        assert request.headers["accept-encoding"] == "identity"
        if host == "models.example.invalid":
            return httpx.Response(302, headers={"Location": "https://cdn.example.invalid/fixture"})
        requests.append((request.headers.get("range"), request.headers.get("if-range")))
        if len(requests) == 1:
            return httpx.Response(200, headers={"ETag": '"immutable"', "Content-Length": str(len(MODEL_BYTES))},
                                  stream=Body(MODEL_BYTES[:CHUNK], pause=True))
        return httpx.Response(206, headers={
            "ETag": '"immutable"', "Content-Range": f"bytes {CHUNK}-{len(MODEL_BYTES) - 1}/{len(MODEL_BYTES)}",
        }, stream=Body(MODEL_BYTES[CHUNK:]))

    config = RuntimeConfig(network_tools_enabled=True)
    options = {"transport": httpx.MockTransport(origin), "resolver": public_dns}

    def session():
        return TestClient(create_app(tmp_path, config, model_transfer_options=options),
                          base_url="http://127.0.0.1:8765")

    def sign_in(client):
        result = client.post("/api/auth/login", json={"password": password})
        client.headers["Authorization"] = "Bearer " + result.json()["token"]

    with session() as client:
        assert client.post(BASE + "/start", json={"model": model.id}).status_code == 401
        sign_in(client)
        assert client.post(BASE + "/start", json={"model": model.id}).status_code == 202
        wait_for(client, lambda state: state["received"] == CHUNK)
        assert client.post(BASE + "/start", json={"model": model.id}).status_code == 409
        assert client.post(BASE + "/cancel").json()["state"] == "cancelled"
        assert not artifact.exists()
    assert next(artifact.parent.glob("*.part")).stat().st_size == CHUNK

    with session() as client:
        sign_in(client)
        assert client.get(BASE).json() == {"state": "idle"}
        assert client.post(BASE + "/start", json={"model": model.id}).status_code == 202
        assert wait_for(client, lambda state: state["state"] in {"completed", "failed"})["state"] == "completed"
    assert artifact.read_bytes() == MODEL_BYTES
    assert requests == [(None, None), (f"bytes={CHUNK}-", '"immutable"')]
    assert list(artifact.parent.iterdir()) == [artifact]


def test_transfer_rejects_unapproved_redirect_and_bad_digest(tmp_path, monkeypatch):
    monkeypatch.setattr("indus.inference.transfers.storage_check", lambda *_: None)
    model = manifest_for(tmp_path)
    events = []
    calls = []

    async def response(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(302, headers={"Location": "https://unapproved.example.invalid/file"})
        payload = MODEL_BYTES[:-1] + b"c"
        return httpx.Response(200, stream=Body(payload))

    def run():
        return asyncio.run(transfer(tmp_path, tmp_path / "runtime-data", model,
                                    lambda *state: events.append(state),
                                    transport=httpx.MockTransport(response), resolver=public_dns))

    with pytest.raises(InferenceError, match="redirect host"):
        run()
    assert len(calls) == 1
    with pytest.raises(InferenceError, match="checksum"):
        run()
    destination = tmp_path / model.artifact
    assert not destination.exists() and list(destination.parent.iterdir()) == []
