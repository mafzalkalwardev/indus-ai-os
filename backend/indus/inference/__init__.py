"""Resource-gated inference with ordered fallback and bounded streaming."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing
import logging
from pathlib import Path

import httpx

from indus.hardware import ResourceBudget
from indus.inference.llama import BackendError, LlamaServer
from indus.inference.manifest import Manifest

MAX_PROMPT_BYTES = 64 * 1024
MAX_OUTPUT_BYTES = 256 * 1024
LOGGER = logging.getLogger(__name__)


class InferenceError(RuntimeError):
    """No usable inference route or an interrupted completion."""


def qwen_prompt(history, message):
    def turn(role, content):
        if role not in {"user", "assistant"} or "<|" in content:
            raise BackendError("A chat message contains unsupported role or control markers")
        return f"<|im_start|>{role}\n{content}<|im_end|>\n"

    prefix = "<|im_start|>system\nYou are a helpful assistant.<|im_end|>\n"
    suffix = turn("user", message) + "<|im_start|>assistant\n"
    size = len((prefix + suffix).encode("utf-8"))
    if size > MAX_PROMPT_BYTES:
        raise BackendError("Chat prompt exceeds the size limit")
    recent = []
    for item in history:
        entry = turn(item["role"], item["content"])
        size += len(entry.encode("utf-8"))
        if size > MAX_PROMPT_BYTES:
            break
        recent.append(entry)
    return prefix + "".join(reversed(recent)) + suffix


def _completed_chat_pairs(history, controls):
    ordered = list(reversed(history))
    # The store returns the latest 32 messages first, so truncation can leave an
    # assistant answer whose user turn fell just outside the retained window.
    if ordered and ordered[0].get("role") == "assistant":
        ordered.pop(0)
    pairs = []
    index = 0
    while index < len(ordered):
        user = ordered[index]
        if user.get("role") != "user" or not isinstance(user.get("content"), str):
            raise BackendError("Chat history is not an ordered user/assistant conversation")
        if any(marker in user["content"] for marker in controls):
            raise BackendError("A chat message contains unsupported template control markers")
        if index + 1 == len(ordered):
            break  # An interrupted prior user turn has no assistant answer to preserve.
        assistant = ordered[index + 1]
        if assistant.get("role") != "assistant" or not isinstance(assistant.get("content"), str):
            raise BackendError("Chat history is not an ordered user/assistant conversation")
        if any(marker in assistant["content"] for marker in controls):
            raise BackendError("A chat message contains unsupported template control markers")
        pairs.append((user["content"].strip(), assistant["content"].strip()))
        index += 2
    return pairs


def llama3_prompt(history, message):
    controls = ("<|",)
    if not isinstance(message, str) or any(marker in message for marker in controls):
        raise BackendError("A chat message contains unsupported template control markers")
    pairs = _completed_chat_pairs(history, controls)

    def render(turns):
        rows = ["<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n"
                "You are a helpful assistant.<|eot_id|>"]
        for user, assistant in turns:
            rows.append(f"<|start_header_id|>user<|end_header_id|>\n\n{user}<|eot_id|>")
            rows.append(f"<|start_header_id|>assistant<|end_header_id|>\n\n{assistant}<|eot_id|>")
        rows.append(f"<|start_header_id|>user<|end_header_id|>\n\n{message.strip()}<|eot_id|>")
        rows.append("<|start_header_id|>assistant<|end_header_id|>\n\n")
        return "".join(rows)

    prompt = render(pairs)
    while len(prompt.encode("utf-8")) > MAX_PROMPT_BYTES and pairs:
        pairs.pop(0)
        prompt = render(pairs)
    if len(prompt.encode("utf-8")) > MAX_PROMPT_BYTES:
        raise BackendError("Chat prompt exceeds the size limit")
    return prompt


def llama2_prompt(history, message):
    controls = ("<s>", "</s>", "[INST]", "[/INST]", "<<SYS>>", "<</SYS>>")
    if not isinstance(message, str) or any(marker in message for marker in controls):
        raise BackendError("A chat message contains unsupported template control markers")
    pairs = _completed_chat_pairs(history, controls)

    def render(turns):
        rows = []
        for index, (user, assistant) in enumerate(turns):
            if index == 0:
                rows.append("<s>[INST] <<SYS>>\nYou are a helpful assistant.\n<</SYS>>\n\n"
                            f"{user} [/INST] {assistant} </s>")
            else:
                rows.append(f"<s>[INST] {user} [/INST] {assistant} </s>")
        user = message.strip()
        if rows:
            rows.append(f"<s>[INST] {user} [/INST]")
        else:
            rows.append("<s>[INST] <<SYS>>\nYou are a helpful assistant.\n<</SYS>>\n\n"
                        f"{user} [/INST]")
        return "".join(rows)

    prompt = render(pairs)
    while len(prompt.encode("utf-8")) > MAX_PROMPT_BYTES and pairs:
        pairs.pop(0)
        prompt = render(pairs)
    if len(prompt.encode("utf-8")) > MAX_PROMPT_BYTES:
        raise BackendError("Chat prompt exceeds the size limit")
    return prompt


CHAT_TEMPLATES = {
    "qwen2.5": qwen_prompt,
    "llama2": llama2_prompt,
    "llama3": llama3_prompt,
}


class ModelManager:
    def __init__(self, home: Path, manifest: Manifest, budget: ResourceBudget, context_limit: int,
                 *, backend_key: str | None = None):
        self.home = home
        self.manifest = manifest
        self.budget = budget
        self.context_limit = context_limit
        self.backend_key = backend_key
        self._slot = asyncio.Semaphore(1)

    async def stream(
        self,
        prompt: str,
        max_tokens: int = 128,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        model_id: str | None = None,
        chat: tuple[list[dict[str, str]], str] | None = None,
        require_chat_template: bool = False,
    ) -> AsyncIterator[str]:
        """Cancel the consuming task to close the HTTP stream immediately."""
        if not prompt.strip() or len(prompt.encode("utf-8")) > MAX_PROMPT_BYTES:
            raise InferenceError("Prompt is empty or too large")
        if not 1 <= max_tokens < self.context_limit:
            raise InferenceError("Output token limit must fit within the context policy")
        if not self.budget.ram_bytes or self.budget.max_parallel < 1:
            raise InferenceError("No verified RAM budget is available for inference")
        if self._slot.locked():
            raise InferenceError("An inference request is already running")

        yielded = False
        emitted_bytes = 0
        reasons = set()
        deadline = asyncio.get_running_loop().time() + 120
        async with self._slot, httpx.AsyncClient(
            transport=transport, trust_env=False, follow_redirects=False, timeout=30
        ) as client:
            for model in self.manifest.models:
                if model_id is not None and model.id != model_id:
                    continue
                if require_chat_template and (model.chat_template not in CHAT_TEMPLATES or chat is None):
                    reasons.add("no supported conversation template")
                    continue
                try:
                    artifact = (self.home / model.artifact).resolve()
                    needed = model.estimated_ram(artifact)
                except (OSError, RuntimeError, ValueError):
                    reasons.add("invalid artifact")
                    continue
                if needed > self.budget.ram_bytes:
                    reasons.add("insufficient RAM")
                    continue
                adapter = LlamaServer(client, model, artifact, self.backend_key)
                try:
                    chat_template = model.chat_template in CHAT_TEMPLATES and chat is not None
                    rendered = CHAT_TEMPLATES[model.chat_template](*chat) if chat_template else prompt
                    async with aclosing(adapter.stream(
                        rendered, max_tokens, self.context_limit, parse_special=chat_template,
                    )) as stream:
                        while True:
                            async with asyncio.timeout_at(deadline):
                                chunk = await anext(stream, None)
                            if chunk is None:
                                break
                            emitted_bytes += len(chunk.encode("utf-8"))
                            if emitted_bytes > MAX_OUTPUT_BYTES:
                                raise BackendError("Model output exceeded the size limit")
                            yielded = True
                            yield chunk
                    if not yielded:
                        raise BackendError("Server completed without generating text")
                    return
                except (
                    BackendError, TimeoutError, httpx.HTTPError,
                    ValueError, KeyError, TypeError, AttributeError,
                ) as error:
                    failure = type(error).__name__
                    if isinstance(error, (BackendError, TimeoutError)):
                        failure = str(error) or failure
                    LOGGER.info("model_attempt_failed", extra={"model_id": model.id, "reason": failure})
                    if yielded:
                        raise InferenceError("Inference stopped after partial output") from None
                    reasons.add(failure)
                    emitted_bytes = 0
                    if asyncio.get_running_loop().time() >= deadline:
                        break
        detail = ", ".join(sorted(reasons)) or "empty manifest"
        raise InferenceError(f"No configured model could complete the request ({detail})")
