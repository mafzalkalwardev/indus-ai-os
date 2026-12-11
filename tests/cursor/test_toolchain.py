"""Portable toolchain discovery and path relocation fixtures."""

from pathlib import Path

from indus.toolchain.discover import discover_toolchain
from indus.toolchain.manifest import default_manifest
from indus.toolchain.paths import expand_portable, rewrite_drive, same_tree_after_move


def test_manifest_covers_required_tools():
    names = {tool.name for tool in default_manifest().tools}
    required = {
        "python", "pip", "nodejs", "npm", "git", "cmake", "ffmpeg",
        "llama-cpp-cpu", "llama-cpp-cuda", "pytest", "wheelhouse", "docs-offline",
        "rustc", "cargo",
    }
    assert required <= names


def test_discover_prefers_portable_layout(tmp_path: Path):
    root = tmp_path / "indus"
    python_dir = root / "toolchain" / "python"
    python_dir.mkdir(parents=True)
    exe = python_dir / ("python.exe" if Path(r"C:\\").exists() else "python")
    # Create a dummy file; health check may fail — discovery should still mark portable present
    # when run_health=False.
    exe.write_text("", encoding="utf-8")
    report = discover_toolchain(root, run_health=False, allow_live=False)
    python_status = next(item for item in report.tools if item.name == "python")
    assert python_status.present and python_status.source == "portable"


def test_relocatable_paths(tmp_path: Path):
    root = tmp_path / "root"
    expanded = expand_portable("{INDUS_ROOT}/toolchain/git", root)
    assert "toolchain" in expanded.as_posix()
    rewritten = rewrite_drive(Path(r"D:\INDUS\app\tool.exe"), "F")
    assert str(rewritten).startswith("F:")
    old, new = tmp_path / "a", tmp_path / "b"
    left, right = same_tree_after_move(old, new, "x/y.txt")
    assert left == old / "x" / "y.txt"
    assert right == new / "x" / "y.txt"
