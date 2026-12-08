"""Read selected GGUF metadata without loading tensors or tokenizer tables."""

from pathlib import Path
import stat
import struct

MAX_METADATA = 64 * 1024**2
SCALARS = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
DISPLAY = {"general.architecture", "general.name", "general.file_type", "general.quantization_version"}


def inspect_gguf(path: Path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or path.suffix.lower() != ".gguf":
        raise ValueError("Expected a regular GGUF file")
    limit = min(info.st_size, MAX_METADATA)
    endian = "<"
    with path.open("rb") as source:
        def read(size, *, keep=True):
            if source.tell() + size > limit:
                raise ValueError("GGUF metadata is truncated or exceeded its read limit")
            if keep:
                data = source.read(size)
                if len(data) != size:
                    raise ValueError("GGUF metadata changed during inspection")
                return data
            source.seek(size, 1)

        def number(code):
            return struct.unpack(endian + code, read(struct.calcsize(code)))[0]

        def string(keep):
            size = number("Q")
            if keep and size > 4096:
                raise ValueError("GGUF metadata string exceeded its display limit")
            raw = read(size, keep=keep)
            return raw.decode("utf-8") if keep else None

        def value(kind, keep=False):
            if kind in SCALARS:
                code = SCALARS[kind]
                return number(code) if keep and kind in {0, 1, 2, 3, 4, 5, 10, 11} else read(
                    struct.calcsize(code), keep=False)
            if kind == 8:
                return string(keep)
            if kind != 9:
                raise ValueError("Unknown GGUF metadata value type")
            item, count = number("I"), number("Q")
            if item in SCALARS:
                read(count * struct.calcsize(SCALARS[item]), keep=False)
            elif item == 8 and count <= 1_000_000:
                for _ in range(count):
                    string(False)
            else:
                raise ValueError("Unsupported GGUF metadata array")

        if read(4) != b"GGUF":
            raise ValueError("Missing GGUF signature")
        version = number("I")
        if version == 0x03000000:
            endian, version = ">", 3
        if version not in {2, 3}:
            raise ValueError("Unsupported GGUF version")
        tensors, count = number("Q"), number("Q")
        if count > 4096:
            raise ValueError("GGUF metadata contains too many keys")
        fields = {}
        seen = set()
        for _ in range(count):
            key = string(True)
            if key in seen:
                raise ValueError("GGUF metadata contains a duplicate key")
            seen.add(key)
            kind = number("I")
            selected = value(kind, key in DISPLAY or key.endswith(".context_length"))
            if selected is not None:
                fields[key] = selected
        return {"version": version, "byte_order": "little" if endian == "<" else "big",
                "tensors": tensors, "bytes": info.st_size, "metadata": fields}
