"""Discover CUDA-enabled llama.cpp runtimes without launching inference."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Callable


CommandRunner = Callable[[list[str], float], tuple[int, str, str]]


@dataclass(frozen=True)
class CudaRuntimeDiscovery:
    executable: str | None
    cuda_build: bool | None
    help_excerpt: str | None
    searched: tuple[str, ...]
    errors: tuple[str, ...] = ()
    live_verified: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _default_runner(command: list[str], timeout: float) -> tuple[int, str, str]:
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return 127, "", str(error)
    return completed.returncode, completed.stdout or "", completed.stderr or ""


CUDA_HINTS = re.compile(
    r"(cuda|ggml-cuda|gpu.?layers|n-gpu-layers|--n-gpu-layers)",
    re.IGNORECASE,
)


def candidate_llama_paths(extra: tuple[Path, ...] = ()) -> list[Path]:
    names = ("llama-server", "llama-server.exe", "server", "server.exe")
    found: list[Path] = []
    for name in names:
        located = shutil.which(name)
        if located:
            found.append(Path(located))
    roots = [
        Path(os.environ.get("INDUS_LLAMA_CUDA", "")),
        Path.cwd() / "runtime" / "llama-cuda",
        Path.cwd() / "runtime-data" / "llama-cuda",
        *extra,
    ]
    for root in roots:
        if not root or str(root) == ".":
            continue
        for name in names:
            candidate = root / name
            if candidate.is_file():
                found.append(candidate)
    # Preserve order, drop duplicates.
    unique: list[Path] = []
    seen: set[str] = set()
    for path in found:
        key = str(path.resolve()) if path.exists() else str(path)
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def inspect_llama_help(
    executable: Path,
    *,
    runner: CommandRunner | None = None,
    timeout: float = 5.0,
) -> tuple[bool | None, str]:
    run = runner or _default_runner
    code, out, err = run([str(executable), "--help"], timeout)
    text = (out or "") + "\n" + (err or "")
    if code not in {0, 1} and not text.strip():
        return None, text[:2000]
    return bool(CUDA_HINTS.search(text)), text[:2000]


def discover_cuda_llama(
    *,
    extra_paths: tuple[Path, ...] = (),
    runner: CommandRunner | None = None,
    allow_live: bool = True,
    fixture_help: dict[str, str] | None = None,
) -> CudaRuntimeDiscovery:
    """Locate a CUDA-capable llama.cpp server binary.

    ``fixture_help`` maps executable path string → help text for offline tests.
    """
    searched: list[str] = []
    errors: list[str] = []
    if not allow_live and not fixture_help and not extra_paths:
        return CudaRuntimeDiscovery(
            executable=None,
            cuda_build=None,
            help_excerpt=None,
            searched=(),
            errors=("live discovery disabled",),
            live_verified=False,
        )

    candidates = list(extra_paths) + (candidate_llama_paths() if allow_live else [])
    fixtures = {str(Path(key)): value for key, value in (fixture_help or {}).items()}
    for path in candidates:
        searched.append(str(path))
        text = fixtures.get(str(path))
        if text is not None:
            return CudaRuntimeDiscovery(
                executable=str(path),
                cuda_build=bool(CUDA_HINTS.search(text)),
                help_excerpt=text[:2000],
                searched=tuple(searched),
                live_verified=False,
            )
        if not path.is_file():
            continue
        cuda_build, excerpt = inspect_llama_help(path, runner=runner)
        if cuda_build:
            return CudaRuntimeDiscovery(
                executable=str(path),
                cuda_build=True,
                help_excerpt=excerpt,
                searched=tuple(searched),
                live_verified=allow_live and runner is None and fixture_help is None,
            )
        errors.append(f"{path}: CUDA flags not detected in --help")
    return CudaRuntimeDiscovery(
        executable=None,
        cuda_build=False if searched else None,
        help_excerpt=None,
        searched=tuple(searched),
        errors=tuple(errors) or ("no llama.cpp CUDA runtime found",),
        live_verified=False,
    )
