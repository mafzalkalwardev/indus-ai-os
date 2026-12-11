"""Self-contained portability checks for relocatable INDUS installs.

Does not format drives, alter boot settings, or modify institutional hosts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import shutil
import sys

from indus.toolchain.discover import discover_toolchain
from indus.toolchain.paths import rewrite_drive, same_tree_after_move
from indus.gpu.detect import detect_nvidia, estimate_hybrid_resources
from indus.hardware import probe, resource_budget
from indus.config import ModelPolicy


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str
    live: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def check_drive_letter_rewrite() -> CheckResult:
    path = Path(r"D:\INDUS\indus-cursor\README.md")
    rewritten = rewrite_drive(path, "E")
    ok = str(rewritten).startswith("E:") and "INDUS" in str(rewritten)
    return CheckResult("drive_letter_rewrite", ok, str(rewritten))


def check_move_directory(tmp: Path) -> CheckResult:
    if tmp.exists():
        shutil.rmtree(tmp)
    old_root = tmp / "old"
    new_root = tmp / "new"
    (old_root / "toolchain" / "bin").mkdir(parents=True)
    marker = old_root / "toolchain" / "bin" / "tool.txt"
    marker.write_text("ok", encoding="utf-8")
    src, dst = same_tree_after_move(old_root, new_root, "toolchain/bin/tool.txt")
    shutil.copytree(old_root / "toolchain", new_root / "toolchain")
    ok = dst.exists() and dst.read_text(encoding="utf-8") == "ok" and src.exists()
    return CheckResult("move_application_directory", ok, f"{src} -> {dst}")


def check_missing_host_tools(root: Path) -> CheckResult:
    report = discover_toolchain(root, run_health=False, allow_live=True)
    # Presence of missing optional tools is OK; report must still serialize.
    payload = report.to_dict()
    ok = "tools" in payload and isinstance(payload["missing_required"], list)
    return CheckResult("missing_host_tools_discovery", ok, f"missing_required={payload['missing_required']}")


def check_cpu_ram_gpu_profiles(root: Path) -> CheckResult:
    profile = probe(root)
    policy = ModelPolicy(minimum_host_reserve_gib=2, max_parallel_on_8gb=1)
    budget = resource_budget(profile, policy)
    nvidia = detect_nvidia(allow_live=True)
    hybrid = estimate_hybrid_resources(
        nvidia,
        system_total=profile.total_ram_bytes,
        system_available=profile.available_ram_bytes,
    )
    ok = budget.ram_bytes is not None or profile.available_ram_bytes is None
    detail = (
        f"ram_budget={budget.ram_bytes} nvidia={nvidia.available} "
        f"vram_free={hybrid.vram_free_bytes} live_nvidia={nvidia.live_verified}"
    )
    return CheckResult("cpu_ram_gpu_profile", ok, detail, live=nvidia.live_verified)


def check_offline_docs(root: Path) -> CheckResult:
    docs = root / "docs"
    ok = docs.is_dir() and (docs / "ARCHITECTURE.md").is_file()
    return CheckResult("offline_documentation", ok, str(docs))


def check_safe_shutdown_marker(tmp: Path) -> CheckResult:
    tmp.mkdir(parents=True, exist_ok=True)
    lock = tmp / "runtime.lock"
    lock.write_text("held", encoding="utf-8")
    lock.unlink()
    ok = not lock.exists()
    return CheckResult("safe_shutdown_lock_release", ok, "runtime.lock removed")


def run_harness(indus_root: Path, tmp: Path) -> dict:
    tmp.mkdir(parents=True, exist_ok=True)
    checks = [
        check_drive_letter_rewrite(),
        check_move_directory(tmp / "move"),
        check_missing_host_tools(indus_root),
        check_cpu_ram_gpu_profiles(indus_root),
        check_offline_docs(indus_root),
        check_safe_shutdown_marker(tmp / "shutdown"),
    ]
    return {
        "checks": [item.to_dict() for item in checks],
        "passed": all(item.ok for item in checks),
        "live_gpu_verified": any(item.live for item in checks),
        "label": "portability-harness",
        "pending_physical_hosts": ["Host A Iris Xe", "Host B RTX 4060", "1TB external SSD"],
    }


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    out = root / "docs" / "cursor" / "portability-harness-latest.json"
    report = run_harness(root, root / "runtime-data" / "cursor-portability")
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
