"""Client for an owner-managed, single-slot llama.cpp HTTP server."""

from collections.abc import AsyncIterator
import json
import os
from pathlib import Path

import httpx

from indus.inference.manifest import Model

MAX_RESPONSE_BYTES = 4 * 1024**2
STOP_SEQUENCES = {
    "qwen2.5": ["<|im_end|>", "<|endoftext|>"],
    "llama2": ["</s>"],
    "llama3": ["<|eot_id|>", "<|end_of_text|>"],
}


class BackendError(RuntimeError):
    """The local server is unavailable or returned an incompatible response."""


class ContextError(BackendError):
    """The request exceeds the model's context."""


async def _json_response(client, method, url, **options):
    async with client.stream(method, url, **options) as response:
        response.raise_for_status()
        body = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=4096):
            body.extend(chunk)
            if len(body) > MAX_RESPONSE_BYTES:
                raise BackendError("Backend response exceeded the size limit")
    return json.loads(body)


async def _lines(response) -> AsyncIterator[bytes]:
    pending = bytearray()
    async for chunk in response.aiter_bytes():
        parts = chunk.split(b"\n")
        pending.extend(parts[0])
        for part in parts[1:]:
            if len(pending) > MAX_RESPONSE_BYTES:
                raise BackendError("Backend stream line exceeded the size limit")
            yield bytes(pending).rstrip(b"\r")
            pending = bytearray(part)
        if len(pending) > MAX_RESPONSE_BYTES:
            raise BackendError("Backend stream line exceeded the size limit")
    if pending:
        raise BackendError("Backend returned an incomplete stream line")


class LlamaServer:
    def __init__(self, client: httpx.AsyncClient, model: Model, artifact: Path, key: str | None = None):
        self.client = client
        self.model = model
        self.artifact = artifact
        self.key = key

    def headers(self):
        if self.key is not None:
            return {"Authorization": "Bearer " + self.key}
        if self.model.backend_key_env is None:
            return {}
        token = os.environ.get(self.model.backend_key_env)
        if not token or len(token) > 1024 or not token.isascii() or any(char.isspace() for char in token):
            raise BackendError("Configured backend credential is unavailable")
        return {"Authorization": "Bearer " + token}

    async def request(self, method: str, path: str, **options):
        return await _json_response(self.client, method, self.model.endpoint + path,
                                    headers=self.headers(), **options)

    async def health(self) -> bool:
        return (await self.request("GET", "/health"))["status"] == "ok"

    async def list_models(self) -> tuple[str, ...]:
        return tuple(item["id"] for item in (await self.request("GET", "/v1/models"))["data"])

    async def probe(self) -> int:
        if not await self.health() or self.model.id not in await self.list_models():
            raise BackendError("Configured model is unavailable")
        props = await self.request("GET", "/props")
        context = props["default_generation_settings"]["n_ctx"]
        if type(context) is not int or not 2 <= context <= self.model.context_tokens:
            raise BackendError("Server context exceeds manifest limits or is invalid")
        reported_path = Path(props["model_path"])
        if not reported_path.is_absolute() or reported_path != self.artifact:
            raise BackendError("Server model path differs from the manifest artifact")
        if type(props["total_slots"]) is not int or props["total_slots"] != 1:
            raise BackendError("Expected a single-slot inference server")
        return context

    async def stream(self, prompt: str, max_tokens: int, context_limit: int,
                     *, parse_special: bool = False) -> AsyncIterator[str]:
        context = min(await self.probe(), context_limit)
        tokenized = await self.request("POST", "/tokenize", json={
            "content": prompt, "add_special": not parse_special, "parse_special": parse_special,
        })
        tokens = tokenized["tokens"]
        if not isinstance(tokens, list) or not tokens or any(type(token) is not int for token in tokens):
            raise BackendError("Invalid tokenization response")
        if len(tokens) + max_tokens > context:
            raise ContextError("Prompt and requested output exceed the available context")

        request = {"prompt": tokens, "n_predict": max_tokens, "stream": True}
        if parse_special and self.model.chat_template in STOP_SEQUENCES:
            request["stop"] = STOP_SEQUENCES[self.model.chat_template]
        async with self.client.stream("POST", self.model.endpoint + "/completion",
                                      headers=self.headers(), json=request) as response:
            response.raise_for_status()
            if response.headers.get("content-type", "").split(";")[0].strip().lower() != "text/event-stream":
                raise BackendError("Expected a server-sent event stream")
            async for line in _lines(response):
                if not line.startswith(b"data:"):
                    continue
                event = json.loads(line[5:])
                if "error" in event:
                    raise BackendError("Model generation failed")
                content = event.get("content", "")
                stop = event.get("stop")
                if not isinstance(content, str) or type(stop) is not bool:
                    raise BackendError("Invalid generation response")
                if content:
                    yield content
                if stop:
                    return
        raise BackendError("Backend stream ended without a completion event")
