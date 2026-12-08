"""Platform probes and the conservative resource budget used for model selection."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import platform
import shutil

GIB = 1024**3


@dataclass(frozen=True)
class GPU:
    name: str
    shared_gpu: bool | None
    dedicated_vram_bytes: int | None
    shared_system_bytes: int | None = None


@dataclass(frozen=True)
class HardwareProfile:
    os: str
    arch: str
    cpu_flags: tuple[str, ...] | None
    logical_cpus: int | None
    total_ram_bytes: int | None
    available_ram_bytes: int | None
    storage_free_bytes: int | None
    gpus: tuple[GPU, ...] | None


@dataclass(frozen=True)
class ResourceBudget:
    ram_bytes: int | None
    storage_free_bytes: int | None
    max_parallel: int


def probe(path: Path) -> HardwareProfile:
    system = platform.system()
    total = available = flags = gpus = None
    if system == "Windows":
        from indus.hardware import windows

        total, available = windows.memory()
        gpus = windows.gpus()
    elif system == "Linux":
        from indus.hardware import linux

        total, available = linux.memory()
        flags = linux.cpu_flags()
        gpus = linux.gpus()

    # The configured data directory may not exist on the first run.
    target = next((parent for parent in (path, *path.parents) if parent.exists()), path)
    try:
        storage = shutil.disk_usage(target).free
    except OSError:
        storage = None
    return HardwareProfile(
        system, platform.machine(), flags, os.cpu_count(), total, available, storage, gpus
    )


def resource_budget(profile: HardwareProfile, home: Path) -> ResourceBudget:
    policy = home / "config" / "model-policy.json"
    try:
        runtime = json.loads(policy.read_text(encoding="utf-8"))["runtime"]
        reserve = runtime["minimum_host_reserve_gib"]
        max_parallel = runtime["max_parallel_on_8gb"]
        if type(reserve) is not int or reserve < 0 or type(max_parallel) is not int or max_parallel < 1:
            raise ValueError("expected a nonnegative integer reserve and positive concurrency")
    except FileNotFoundError:
        reserve, max_parallel = 2, 1
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Invalid model policy {policy}") from error

    ram = profile.available_ram_bytes
    if ram is not None:
        ram = max(0, ram - reserve * GIB)
    # Higher concurrency requires measured backend performance.
    parallel = min(max_parallel, 1) if ram else 0
    return ResourceBudget(ram, profile.storage_free_bytes, parallel)
