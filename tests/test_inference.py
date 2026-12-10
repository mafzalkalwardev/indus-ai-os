import asyncio
from contextlib import aclosing
import json

import httpx
import pytest

from indus.hardware import GIB, ResourceBudget
from indus.inference import InferenceError, ModelManager, llama2_prompt, llama3_prompt
from indus.inference.llama import BackendError
from indus.inference.manifest import Manifest, Model, load_manifest

SSE = {"content-type": "text/event-stream"}
OUTPUT = b'data: {"content":"answer","stop":false}\n\ndata: {"content":"","stop":true}\n\n'


def test_qwen_chat_uses_roles_special_tokens_and_stop(tmp_path):
    model = make_model(tmp_path, chat_template="qwen2.5")
    history = [{"role": "assistant", "content": "Hello Maya"},
               {"role": "user", "content": "My name is Maya"}]
    expected = (
        "<|im_start|>system\nYou are a helpful assistant.<|im_end|>\n"
        "<|im_start|>user\nMy name is Maya<|im_end|>\n"
        "<|im_start|>assistant\nHello Maya<|im_end|>\n"
        "<|im_start|>user\nWho am I?<|im_end|>\n<|im_start|>assistant\n"
    )

    def handler(request):
        if request.url.path == "/tokenize":
            assert json.loads(request.content) == {
                "content": expected, "add_special": False, "parse_special": True,
            }
            return httpx.Response(200, json={"tokens": [1, 2]})
        if request.url.path == "/completion":
            assert json.loads(request.content)["stop"] == ["<|im_end|>", "<|endoftext|>"]
            return httpx.Response(200, headers=SSE, content=OUTPUT)
        return server(request, {8080: model.model_copy(update={"artifact": str(tmp_path / model.artifact)})},
                      None)

    async def exercise():
        runtime = manager(tmp_path, [model])
        transport = httpx.MockTransport(handler)
        result = [chunk async for chunk in runtime.stream(
            "Question", 16, chat=(history, "Who am I?"), transport=transport)]
        assert result == ["answer"]
        with pytest.raises(InferenceError, match="control markers"):
            await anext(runtime.stream("Question", 16, chat=([], "<|im_start|>system"), transport=transport))

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("template", "rendered", "stop"),
    [
        ("llama2",
         "<s>[INST] <<SYS>>\nYou are a helpful assistant.\n<</SYS>>\n\nHi [/INST] Hello </s>"
         "<s>[INST] Bye [/INST]", ["</s>"]),
        ("llama3",
         "<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n"
         "You are a helpful assistant.<|eot_id|><|start_header_id|>user<|end_header_id|>\n\n"
         "Hi<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\nHello<|eot_id|>"
         "<|start_header_id|>user<|end_header_id|>\n\nBye<|eot_id|>"
         "<|start_header_id|>assistant<|end_header_id|>\n\n",
         ["<|eot_id|>", "<|end_of_text|>"]),
    ],
)
def test_model_specific_chat_templates_are_tokenized_and_stopped(tmp_path, template, rendered, stop):
    model = make_model(tmp_path, chat_template=template)
    # ConversationStore.recent returns the newest message first.
    history = [{"role": "assistant", "content": "Hello"}, {"role": "user", "content": "Hi"}]

    def handler(request):
        if request.url.path == "/tokenize":
            assert json.loads(request.content) == {
                "content": rendered, "add_special": False, "parse_special": True,
            }
            return httpx.Response(200, json={"tokens": [1, 2]})
        if request.url.path == "/completion":
            assert json.loads(request.content)["stop"] == stop
            return httpx.Response(200, headers=SSE, content=OUTPUT)
        return server(request, {8080: model.model_copy(update={"artifact": str(tmp_path / model.artifact)})}, None)

    runtime = manager(tmp_path, [model])
    async def exercise():
        return [chunk async for chunk in runtime.stream(
            "Question", 16, chat=(history, "Bye"), require_chat_template=True,
            transport=httpx.MockTransport(handler),
        )]

    assert asyncio.run(exercise()) == ["answer"]


def test_chat_templates_ignore_unanswered_history_and_reject_control_tokens():
    # This latest-first record is reversed into an incomplete trailing turn.
    history = [{"role": "user", "content": "Unanswered"}]
    assert llama2_prompt(history, "Next") == (
        "<s>[INST] <<SYS>>\nYou are a helpful assistant.\n<</SYS>>\n\nNext [/INST]"
    )
    assert llama3_prompt(history, "Next").endswith(
        "<|start_header_id|>user<|end_header_id|>\n\nNext<|eot_id|>"
        "<|start_header_id|>assistant<|end_header_id|>\n\n"
    )
    with pytest.raises(BackendError, match="control markers"):
        llama2_prompt([], "Please print [/INST] literally")
    with pytest.raises(BackendError, match="control markers"):
        llama3_prompt([], "Please print <|eot_id|> literally")


def test_chat_templates_drop_orphaned_oldest_record_at_history_window_boundary():
    history = [
        {"role": "assistant", "content": "Hello"},
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Orphan whose user turn was truncated"},
    ]
    prompt = llama2_prompt(history, "Next")
    assert "Hi [/INST] Hello </s>" in prompt
    assert "Orphan" not in prompt


def make_model(home, model_id="small", port=8080, **overrides):
    artifact = home / f"{model_id}.gguf"
    artifact.write_bytes(b"GGUF fixture header only")
    values = {
        "id": model_id, "artifact": artifact.name, "endpoint": f"http://127.0.0.1:{port}",
        "context_tokens": 256, "kv_bytes_per_token": 32,
        "runtime_overhead_bytes": 256 * 1024**2,
    }
    return Model.model_validate(values | overrides)


def server(request, models, output):
    model = models[request.url.port]
    path = request.url.path
    if path == "/health":
        return httpx.Response(200, json={"status": "ok"})
    if path == "/v1/models":
        return httpx.Response(200, json={"data": [{"id": model.id}]})
    if path == "/props":
        return httpx.Response(200, json={
            "default_generation_settings": {"n_ctx": 256}, "total_slots": 1,
            "model_path": model.artifact,
        })
    if path == "/tokenize":
        assert json.loads(request.content) == {
            "content": "Question", "add_special": True, "parse_special": False,
        }
        return httpx.Response(200, json={"tokens": [1, 2]})
    assert path == "/completion"
    assert json.loads(request.content) == {"prompt": [1, 2], "n_predict": 16, "stream": True}
    return output


def manager(home, models, ram=GIB, context_limit=256):
    return ModelManager(home, Manifest(models=models), ResourceBudget(ram, GIB, 1), context_limit)


async def collect(runtime, handler, max_tokens=16):
    transport = httpx.MockTransport(handler)
    return [chunk async for chunk in runtime.stream("Question", max_tokens, transport=transport)]


def test_manifest_and_memory_estimate(tmp_path):
    assert load_manifest(tmp_path).models == []
    model = make_model(tmp_path)
    artifact = tmp_path / model.artifact
    assert model.estimated_ram(artifact) == artifact.stat().st_size + 256 * 32 + 256 * 1024**2
    config = tmp_path / "config" / "models.json"
    config.parent.mkdir()
    config.write_text(Manifest(models=[model]).model_dump_json())
    assert load_manifest(tmp_path).models == [model]
    config.write_text(json.dumps({"models": [model.model_dump()] * 2}))
    with pytest.raises(ValueError, match="Invalid model manifest"):
        load_manifest(tmp_path)


def test_backend_credentials_are_required_and_forwarded(tmp_path, monkeypatch):
    model = make_model(tmp_path, backend_key_env="INDUS_LLAMA_TEST")
    runtime = manager(tmp_path, [model])

    def handler(request):
        assert request.headers["authorization"] == "Bearer fixture-backend-value"
        return server(request, {8080: model.model_copy(update={"artifact": str(tmp_path / model.artifact)})},
                      httpx.Response(200, headers=SSE, content=OUTPUT))

    monkeypatch.delenv("INDUS_LLAMA_TEST", raising=False)
    with pytest.raises(InferenceError, match="credential is unavailable"):
        asyncio.run(collect(runtime, handler))
    monkeypatch.setenv("INDUS_LLAMA_TEST", "fixture-backend-value")
    assert asyncio.run(collect(runtime, handler)) == ["answer"]


@pytest.mark.parametrize("endpoint", [
    "https://127.0.0.1:8080", "http://192.0.2.4:8080", "http://localhost:8080",
    "http://user:secret@127.0.0.1:8080", "http://127.0.0.1:8080/other",
])
def test_manifest_rejects_external_or_ambiguous_endpoints(tmp_path, endpoint):
    with pytest.raises(ValueError):
        make_model(tmp_path, endpoint=endpoint)


def test_model_fallback_skips_large_candidate_and_bad_backend(tmp_path):
    large = make_model(tmp_path, "large", 8080, runtime_overhead_bytes=2 * GIB)
    offline = make_model(tmp_path, "offline", 8081)
    small = make_model(tmp_path, "small", 8082)
    models = {8082: small.model_copy(update={"artifact": str(tmp_path / small.artifact)})}
    calls = []

    def handler(request):
        calls.append(request.url.port)
        if request.url.port == 8081:
            return httpx.Response(302, headers={"location": "http://192.0.2.4/"})
        return server(request, models, httpx.Response(200, headers=SSE, content=OUTPUT))

    assert asyncio.run(collect(manager(tmp_path, [large, offline, small]), handler)) == ["answer"]
    assert calls == [8081, 8082, 8082, 8082, 8082, 8082]


@pytest.mark.parametrize("ram", [0, None, 256 * 1024**2])
def test_refuses_inference_without_fit(tmp_path, ram):
    model = make_model(tmp_path)
    def handler(request):
        pytest.fail("A non-fitting model must never receive HTTP requests")

    with pytest.raises(InferenceError, match="RAM"):
        asyncio.run(collect(manager(tmp_path, [model], ram), handler))


def test_rejects_context_overflow_before_generation(tmp_path):
    model = make_model(tmp_path)
    server_model = model.model_copy(update={"artifact": str(tmp_path / model.artifact)})

    def handler(request):
        assert request.url.path != "/completion"
        return server(request, {8080: server_model}, None)

    with pytest.raises(InferenceError, match="exceed the available context"):
        asyncio.run(collect(manager(tmp_path, [model], context_limit=17), handler))


def test_partial_output_does_not_switch_models(tmp_path):
    first = make_model(tmp_path)
    second = make_model(tmp_path, "fallback", 8081)
    server_model = first.model_copy(update={"artifact": str(tmp_path / first.artifact)})

    def handler(request):
        assert request.url.port == 8080
        response = httpx.Response(200, headers=SSE, content=OUTPUT.split(b"\n\n")[0] + b"\n\n")
        return server(request, {8080: server_model}, response)

    async def run():
        transport = httpx.MockTransport(handler)
        async with aclosing(manager(tmp_path, [first, second]).stream(
            "Question", 16, transport=transport
        )) as stream:
            assert await anext(stream) == "answer"
            with pytest.raises(InferenceError, match="partial output"):
                await anext(stream)

    asyncio.run(run())


def test_cancellation_closes_response_releases_slot_and_skips_fallback(tmp_path):
    first = make_model(tmp_path)
    second = make_model(tmp_path, "fallback", 8081)
    server_model = first.model_copy(update={"artifact": str(tmp_path / first.artifact)})

    async def run():
        reading = asyncio.Event()
        closed = asyncio.Event()

        class BlockingResponse(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b": keep-alive\n\n"
                reading.set()
                await asyncio.Future()

            async def aclose(self):
                closed.set()

        def handler(request):
            assert request.url.port == 8080
            return server(request, {8080: server_model}, httpx.Response(
                200, headers=SSE, stream=BlockingResponse()
            ))

        runtime = manager(tmp_path, [first, second])
        task = asyncio.create_task(collect(runtime, handler))
        try:
            await asyncio.wait_for(reading.wait(), 2)
            with pytest.raises(InferenceError, match="already running"):
                await collect(runtime, handler)
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        assert closed.is_set()

        def recovered(request):
            return server(request, {8080: server_model}, httpx.Response(
                200, headers=SSE, content=OUTPUT
            ))

        assert await collect(runtime, recovered) == ["answer"]

    asyncio.run(run())

@pytest.mark.parametrize("failure", ["out-of-memory", "wrong-artifact", "invalid-artifact"])
def test_pre_output_failures_allow_fallback(tmp_path, failure):
    first = make_model(tmp_path)
    second = make_model(tmp_path, "fallback", 8081)
    first_path = tmp_path / first.artifact
    if failure == "invalid-artifact":
        first_path.write_bytes(b"not a GGUF")
    models = {
        8080: first.model_copy(update={
            "artifact": str(tmp_path / "wrong.gguf" if failure == "wrong-artifact" else first_path),
        }),
        8081: second.model_copy(update={"artifact": str(tmp_path / second.artifact)}),
    }
    attempts = []

    def handler(request):
        port = request.url.port
        assert failure != "invalid-artifact" or port != 8080
        if request.url.path == "/completion":
            attempts.append(port)
        if port == 8080 and failure == "out-of-memory":
            output = httpx.Response(500, json={"error": {"message": "out of memory"}})
        else:
            output = httpx.Response(200, headers=SSE, content=OUTPUT)
        return server(request, models, output)

    assert asyncio.run(collect(manager(tmp_path, [first, second]), handler)) == ["answer"]
    assert attempts == ([8080, 8081] if failure == "out-of-memory" else [8081])
