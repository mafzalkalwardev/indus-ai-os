import json
from pathlib import Path
import platform
import subprocess
import sys
import sysconfig

import pytest

from indus.config import ModelPolicy, load_model_policy
from indus.hardware import GIB, HardwareProfile, ResourceBudget, linux, resource_budget


def test_linux_procfs(tmp_path):
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal: 8192 kB\nMemFree: 256 kB\nMemAvailable: 4096 kB\n")
    assert linux.memory(meminfo) == (8192 * 1024, 4096 * 1024)
    meminfo.write_text("MemTotal: 8192 kB\nMemFree: 256 kB\n")
    assert linux.memory(meminfo) == (8192 * 1024, None)
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text("flags : avx sse2 avx2\nflags : avx sse2\n")
    assert linux.cpu_flags(cpuinfo) == ("avx", "sse2")


def test_linux_drm_dedicated_and_unknown(tmp_path):
    device = tmp_path / "card0" / "device"
    tile = device / "tile0"
    tile.mkdir(parents=True)
    (device / "vendor").write_text("0x8086\n")
    (device / "device").write_text("0x56a0\n")
    (tile / "physical_vram_size_bytes").write_text(str(4 * GIB))
    (tmp_path / "card0-HDMI-A-1").mkdir()
    amd = tmp_path / "card1" / "device"
    amd.mkdir(parents=True)
    (amd / "mem_info_vram_total").write_text(str(GIB))
    first, second = linux.gpus(tmp_path)
    assert (first.name, first.shared_gpu, first.dedicated_vram_bytes) == ("0x8086:0x56a0", False, 4 * GIB)
    assert second.shared_gpu is None
    assert second.dedicated_vram_bytes is None
    assert linux.gpus(tmp_path / "missing") is None


def test_linux_missing_procfs(tmp_path):
    assert linux.memory(tmp_path / "missing") == (None, None)
    assert linux.cpu_flags(tmp_path / "missing") is None


@pytest.mark.parametrize(("available", "expected", "parallel"), [
    (None, None, 0), (GIB, 0, 0), (3 * GIB, GIB, 1),
])
def test_budget_reserves_ram(available, expected, parallel):
    profile = HardwareProfile("Linux", "x86_64", None, 4, 8 * GIB, available, 3 * GIB, None)
    assert resource_budget(profile, ModelPolicy()) == ResourceBudget(expected, 3 * GIB, parallel)


def test_configured_budget_and_invalid_policy(tmp_path):
    path = tmp_path / "config" / "model-policy.json"
    path.parent.mkdir()
    path.write_text('{"runtime":{"minimum_host_reserve_gib":3,"max_parallel_on_8gb":1}}')
    profile = HardwareProfile("Linux", "x86_64", None, 4, 8 * GIB, 4 * GIB, None, None)
    assert resource_budget(profile, load_model_policy(tmp_path)) == ResourceBudget(GIB, None, 1)
    path.write_text('{"runtime":{"minimum_host_reserve_gib":-1,"max_parallel_on_8gb":1}}')
    with pytest.raises(ValueError, match="Invalid model policy"):
        resource_budget(profile, load_model_policy(tmp_path))


def test_live_hardware_cli(tmp_path):
    binary_dir = Path(sysconfig.get_path("scripts"))
    executable = binary_dir / ("indus.exe" if sys.platform == "win32" else "indus")
    result = subprocess.run([executable, "hardware", "--home", tmp_path], cwd=tmp_path,
                            check=True, capture_output=True, timeout=20)
    report = json.loads(result.stdout)
    profile = report["profile"]
    assert profile["os"] == platform.system()
    assert 0 <= profile["available_ram_bytes"] <= profile["total_ram_bytes"]
    assert profile["storage_free_bytes"] > 0
    for gpu in profile["gpus"] or []:
        if gpu["shared_gpu"] is True:
            assert gpu["dedicated_vram_bytes"] == 0
