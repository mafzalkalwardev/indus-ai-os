import struct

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
