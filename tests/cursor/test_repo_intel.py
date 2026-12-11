"""Repository intelligence fixture tests."""

from pathlib import Path

from indus.repo_intel.index import build_index, incremental_update
from indus.repo_intel.retrieve import retrieve_relevant
from indus.repo_intel.exclude import is_excluded_file


def test_excludes_secrets_and_models():
    assert is_excluded_file("owner-auth.json")
    assert is_excluded_file("models/qwen.gguf")
    assert is_excluded_file(".env.local")
    assert not is_excluded_file("backend/indus/main.py")


def test_index_symbols_and_retrieval(tmp_path: Path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mathops.py").write_text(
        "import json\n\nclass Calculator:\n    def add(self, a, b):\n        return a + b\n",
        encoding="utf-8",
    )
    (tmp_path / "pkg" / "unused.py").write_text("VALUE = 1\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_math.py").write_text(
        "from pkg.mathops import Calculator\n\ndef test_add():\n    assert Calculator().add(1, 2) == 3\n",
        encoding="utf-8",
    )
    (tmp_path / "runtime-data").mkdir()
    (tmp_path / "runtime-data" / "secret.txt").write_text("nope", encoding="utf-8")

    index = build_index(tmp_path)
    paths = {item.path for item in index.files}
    assert "pkg/mathops.py" in paths
    assert "runtime-data/secret.txt" not in paths
    math = next(item for item in index.files if item.path.endswith("mathops.py"))
    names = {symbol["name"] for symbol in math.symbols}
    assert "Calculator" in names and "add" in names
    assert "tests/test_math.py" in index.tests

    chunks = retrieve_relevant(index, "Calculator add function", tmp_path)
    assert chunks
    assert any("mathops" in item.path for item in chunks)

    (tmp_path / "pkg" / "mathops.py").write_text(
        "class Calculator:\n    def add(self, a, b):\n        return a + b\n\n"
        "def multiply(a, b):\n    return a * b\n",
        encoding="utf-8",
    )
    updated = incremental_update(index, tmp_path, ["pkg/mathops.py"])
    math2 = next(item for item in updated.files if item.path.endswith("mathops.py"))
    assert any(symbol["name"] == "multiply" for symbol in math2.symbols)
