"""Inference endpoint adapters for benchmarks (fixture + OpenAI-compatible HTTP)."""

from __future__ import annotations

from dataclasses import dataclass
import json
import time
from typing import Protocol
from urllib.error import URLError, HTTPError
from urllib.request import Request, urlopen


@dataclass
class CompletionResult:
    text: str
    startup_ms: float | None
    time_to_first_token_ms: float | None
    prompt_tokens: int | None
    completion_tokens: int | None
    elapsed_ms: float
    ram_bytes: int | None = None
    vram_bytes: int | None = None
    peak_memory_bytes: int | None = None


class InferenceEndpoint(Protocol):
    model_id: str
    architecture: str

    def complete(self, prompt: str, max_tokens: int) -> CompletionResult: ...


class FixtureEndpoint:
    """Deterministic offline endpoint that returns expected answers for known tasks."""

    def __init__(self, model_id: str, architecture: str, responses: dict[str, str]):
        self.model_id = model_id
        self.architecture = architecture
        self.responses = responses
        self._started = False
        self._startup_ms = 0.0

    def complete(self, prompt: str, max_tokens: int) -> CompletionResult:
        started = time.perf_counter()
        if not self._started:
            self._startup_ms = 5.0
            self._started = True
        # Match by exact prompt first, else by substring key.
        text = self.responses.get(prompt)
        if text is None:
            for key, value in self.responses.items():
                if key in prompt:
                    text = value
                    break
        if text is None:
            text = ""
        # Simulate tiny TTFT / generation.
        elapsed = (time.perf_counter() - started) * 1000.0
        tokens = max(1, len(text.split()))
        return CompletionResult(
            text=text[: max_tokens * 8],
            startup_ms=self._startup_ms,
            time_to_first_token_ms=2.0,
            prompt_tokens=max(1, len(prompt.split())),
            completion_tokens=tokens,
            elapsed_ms=max(elapsed, 1.0),
            ram_bytes=256 * 1024 * 1024,
            vram_bytes=0,
            peak_memory_bytes=300 * 1024 * 1024,
        )


class OpenAICompatibleEndpoint:
    """POST /v1/chat/completions against a local loopback server (opt-in live)."""

    def __init__(self, model_id: str, architecture: str, base_url: str, timeout: float = 60.0):
        self.model_id = model_id
        self.architecture = architecture
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._startup_ms: float | None = None

    def complete(self, prompt: str, max_tokens: int) -> CompletionResult:
        payload = json.dumps(
            {
                "model": self.model_id,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
                "temperature": 0,
            }
        ).encode("utf-8")
        request = Request(
            f"{self.base_url}/v1/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        t0 = time.perf_counter()
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
        except (URLError, HTTPError, TimeoutError) as error:
            raise RuntimeError(f"Endpoint error: {error}") from error
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if self._startup_ms is None:
            self._startup_ms = elapsed_ms
        data = json.loads(body)
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        return CompletionResult(
            text=text,
            startup_ms=self._startup_ms,
            time_to_first_token_ms=None,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            elapsed_ms=elapsed_ms,
        )
