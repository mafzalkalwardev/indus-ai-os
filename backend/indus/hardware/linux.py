"""Read-only Linux procfs and DRM probes."""

from pathlib import Path
import re

from indus.hardware import GPU


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None


def memory(path: Path = Path("/proc/meminfo")) -> tuple[int | None, int | None]:
    values = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+) kB$", read_text(path) or "", re.M))
    total, available = (int(values[key]) * 1024 if key in values else None
                        for key in ("MemTotal", "MemAvailable"))
    return total, available


def cpu_flags(path: Path = Path("/proc/cpuinfo")) -> tuple[str, ...] | None:
    rows = re.findall(r"^(?:flags|Features)\s*:\s*(.+)$", read_text(path) or "", re.M)
    if not rows:
        return None
    return tuple(sorted(set.intersection(*(set(row.split()) for row in rows))))


def gpus(root: Path = Path("/sys/class/drm")) -> tuple[GPU, ...] | None:
    try:
        cards = sorted(path for path in root.iterdir() if re.fullmatch(r"card\d+", path.name))
    except OSError:
        return None
    adapters = []
    for card in cards:
        device = card / "device"
        vendor, product = (read_text(device / name) for name in ("vendor", "device"))
        name = f"{vendor}:{product}" if vendor and product else card.name
        dedicated = None
        # Xe's physical VRAM attribute describes local device memory when exported.
        # The amount from AMD's generic VRAM counter can include UMA reservations.
        vram = read_text(device / "tile0" / "physical_vram_size_bytes")
        if vram and vram.isdecimal() and int(vram) > 0:
            dedicated = int(vram)
        adapters.append(GPU(name, False if dedicated is not None else None, dedicated))
    return tuple(adapters)
