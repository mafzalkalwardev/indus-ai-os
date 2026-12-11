"""NVIDIA GPU and driver detection via nvidia-smi and optional NVML.

Live queries run only when nvidia-smi is present. Fixture mode accepts
injected command output so hosts without an NVIDIA GPU can still test.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Callable


HOST_RESERVE_GIB = 2
MiB = 1024**2
GiB = 1024**3


@dataclass(frozen=True)
class NvidiaDevice:
    index: int
    name: str
    uuid: str | None
    dedicated_vram_total_mib: int | None
    dedicated_vram_used_mib: int | None
    dedicated_vram_free_mib: int | None
    driver_version: str | None
    cuda_version: str | None

    @property
    def dedicated_vram_total_bytes(self) -> int | None:
        return None if self.dedicated_vram_total_mib is None else self.dedicated_vram_total_mib * MiB

    @property
    def dedicated_vram_free_bytes(self) -> int | None:
        return None if self.dedicated_vram_free_mib is None else self.dedicated_vram_free_mib * MiB


@dataclass(frozen=True)
class NvidiaGpuReport:
    available: bool
    nvidia_smi_path: str | None
    driver_version: str | None
    cuda_version: str | None
    devices: tuple[NvidiaDevice, ...] = ()
    errors: tuple[str, ...] = ()
    source: str = "none"
    live_verified: bool = False

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["devices"] = [asdict(device) for device in self.devices]
        return payload


CommandRunner = Callable[[list[str], float], tuple[int, str, str]]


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


def find_nvidia_smi(extra_paths: tuple[Path, ...] = ()) -> Path | None:
    located = shutil.which("nvidia-smi")
    if located:
        return Path(located)
    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "NVIDIA Corporation"
        / "NVSMI"
        / "nvidia-smi.exe",
        Path("/usr/bin/nvidia-smi"),
        Path("/usr/local/bin/nvidia-smi"),
        *extra_paths,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


_QUERY = (
    "index,name,uuid,memory.total,memory.used,memory.free,driver_version"
)


def _parse_memory(token: str) -> int | None:
    token = token.strip().replace("MiB", "").replace("[N/A]", "").strip()
    if not token or token.upper() == "N/A":
        return None
    try:
        return int(float(token))
    except ValueError:
        return None


def parse_nvidia_smi_csv(stdout: str, cuda_version: str | None = None) -> tuple[NvidiaDevice, ...]:
    devices: list[NvidiaDevice] = []
    for raw in stdout.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("index"):
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 7:
            continue
        try:
            index = int(parts[0])
        except ValueError:
            continue
        devices.append(
            NvidiaDevice(
                index=index,
                name=parts[1],
                uuid=None if parts[2] in {"", "[N/A]"} else parts[2],
                dedicated_vram_total_mib=_parse_memory(parts[3]),
                dedicated_vram_used_mib=_parse_memory(parts[4]),
                dedicated_vram_free_mib=_parse_memory(parts[5]),
                driver_version=None if parts[6] in {"", "[N/A]"} else parts[6],
                cuda_version=cuda_version,
            )
        )
    return tuple(devices)


def parse_cuda_version(stdout: str) -> str | None:
    match = re.search(r"CUDA Version:\s*([0-9.]+)", stdout)
    return match.group(1) if match else None


def detect_nvidia(
    *,
    runner: CommandRunner | None = None,
    smi_path: Path | None = None,
    timeout: float = 5.0,
    allow_live: bool = True,
) -> NvidiaGpuReport:
    """Detect NVIDIA GPUs.

    When ``allow_live`` is False, only an explicit ``smi_path`` fixture path may
    be used; otherwise the report marks hardware as unavailable without probing.
    """
    run = runner or _default_runner
    errors: list[str] = []
    path = smi_path if smi_path is not None else (find_nvidia_smi() if allow_live else None)
    if path is None:
        return NvidiaGpuReport(
            available=False,
            nvidia_smi_path=None,
            driver_version=None,
            cuda_version=None,
            errors=("nvidia-smi not found",),
            source="absent",
            live_verified=False,
        )

    # Header probe for CUDA version string.
    code, header_out, header_err = run([str(path)], timeout)
    cuda_version = parse_cuda_version(header_out)
    if code != 0 and not cuda_version:
        errors.append(header_err.strip() or f"nvidia-smi exited {code}")

    query = [
        str(path),
        f"--query-gpu={_QUERY}",
        "--format=csv,noheader,nounits",
    ]
    q_code, q_out, q_err = run(query, timeout)
    if q_code != 0:
        errors.append(q_err.strip() or f"nvidia-smi query exited {q_code}")
        return NvidiaGpuReport(
            available=False,
            nvidia_smi_path=str(path),
            driver_version=None,
            cuda_version=cuda_version,
            errors=tuple(errors),
            source="nvidia-smi",
            live_verified=allow_live and runner is None,
        )

    devices = parse_nvidia_smi_csv(q_out, cuda_version=cuda_version)
    driver = devices[0].driver_version if devices else None
    live = allow_live and runner is None and smi_path is None
    return NvidiaGpuReport(
        available=bool(devices),
        nvidia_smi_path=str(path),
        driver_version=driver,
        cuda_version=cuda_version,
        devices=devices,
        errors=tuple(errors),
        source="nvidia-smi" if devices else "nvidia-smi-empty",
        live_verified=live and bool(devices),
    )


def system_ram_bytes() -> tuple[int | None, int | None]:
    """Return (total, available) system RAM without treating VRAM as interchangeable."""
    try:
        from indus.hardware import probe

        profile = probe(Path.cwd())
        return profile.total_ram_bytes, profile.available_ram_bytes
    except Exception:
        return None, None


@dataclass
class HybridResourceEstimate:
    """CPU/GPU hybrid estimate. System RAM and VRAM are never summed as one pool."""

    system_ram_total_bytes: int | None
    system_ram_available_bytes: int | None
    system_ram_budget_bytes: int | None
    vram_total_bytes: int | None
    vram_free_bytes: int | None
    host_reserve_bytes: int = HOST_RESERVE_GIB * GiB
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def estimate_hybrid_resources(
    report: NvidiaGpuReport,
    *,
    host_reserve_gib: int = HOST_RESERVE_GIB,
    system_total: int | None = None,
    system_available: int | None = None,
) -> HybridResourceEstimate:
    if system_total is None or system_available is None:
        measured_total, measured_available = system_ram_bytes()
        system_total = measured_total if system_total is None else system_total
        system_available = measured_available if system_available is None else system_available
    reserve = host_reserve_gib * GiB
    budget = None if system_available is None else max(0, system_available - reserve)
    vram_total = vram_free = None
    notes = [
        "System RAM and dedicated VRAM are separate pools.",
        f"Host reserve of {host_reserve_gib} GiB is applied only to system RAM.",
    ]
    if report.devices:
        totals = [d.dedicated_vram_total_bytes for d in report.devices if d.dedicated_vram_total_bytes]
        frees = [d.dedicated_vram_free_bytes for d in report.devices if d.dedicated_vram_free_bytes is not None]
        if totals:
            vram_total = max(totals)
        if frees:
            vram_free = max(frees)
        if len(report.devices) > 1:
            notes.append(f"Multiple GPUs detected ({len(report.devices)}); planning uses the largest free VRAM device.")
    else:
        notes.append("No NVIDIA device; CPU-only path remains available.")
    return HybridResourceEstimate(
        system_ram_total_bytes=system_total,
        system_ram_available_bytes=system_available,
        system_ram_budget_bytes=budget,
        vram_total_bytes=vram_total,
        vram_free_bytes=vram_free,
        host_reserve_bytes=reserve,
        notes=notes,
    )
