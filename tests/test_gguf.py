import hashlib
import json
import struct
import subprocess
import sys

import pytest

from indus.inference.gguf import inspect_gguf


@pytest.mark.parametrize("order", ["<", ">"])
def test_gguf_metadata_skips_tokenizer_and_rejects_truncation(tmp_path, order):
    def packed(fmt, *values):
        return struct.pack(order + fmt, *values)

    def string(value):
        return packed("Q", len(value)) + value

    file = tmp_path / "fixture.gguf"
    data = (b"GGUF" + packed("IQQ", 3, 5, 3)
            + string(b"general.architecture") + packed("I", 8) + string(b"llama")
            + string(b"tokenizer.ggml.tokens") + packed("IIQ", 9, 8, 1) + string(b"hidden")
            + string(b"llama.context_length") + packed("II", 4, 2048))
    file.write_bytes(data)
    assert inspect_gguf(file)["metadata"] == {"general.architecture": "llama", "llama.context_length": 2048}
    file.write_bytes(data[:-1])
    with pytest.raises(ValueError, match="truncated"):
        inspect_gguf(file)


def test_register_model_checks_digest_and_preserves_manifest(tmp_path):
    artifact = tmp_path / "runtime-data/fixture.gguf"
    artifact.parent.mkdir()
    contents = b"GGUF" + struct.pack("<IQQ", 3, 0, 0)
    artifact.write_bytes(contents)
    record = tmp_path / "record.json"
    model = {"id": "fixture", "artifact": "runtime-data/fixture.gguf", "endpoint": "http://127.0.0.1:8080",
             "context_tokens": 128, "kv_bytes_per_token": 1, "runtime_overhead_bytes": 256 * 1024**2,
             "license": "Fixture", "sha256": "0" * 64}
    command = [sys.executable, "-m", "indus", "register-model", "--home", tmp_path, "--model-record", record]

    def run():
        record.write_text(json.dumps(model))
        return subprocess.run(command, capture_output=True, text=True, timeout=20)

    manifest = tmp_path / "config/models.json"
    assert run().returncode == 1 and not manifest.exists()
    model["sha256"] = hashlib.sha256(contents).hexdigest()
    result = run()
    assert result.returncode == 0, result.stderr
    original = manifest.read_bytes()
    assert json.loads(original)["models"][0]["id"] == "fixture"
    assert run().returncode == 1 and manifest.read_bytes() == original
