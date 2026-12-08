"""Plan and run a snapshot-based Debian XFCE live-build on an authorized host."""

import argparse
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import stat
import subprocess
import sys

from prepare_live import stage, validate_layout


RESERVE_BYTES = 10 * 1024**3
TOOLS = ("lb", "debootstrap", "dpkg-query", "xorriso")
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
ISO_NAME = "indus-live-amd64.hybrid.iso"
BOOT_ENTRY = re.compile(r"^El Torito boot img\s*:\s*\d+\s+(BIOS|UEFI)\s+y\s", re.MULTILINE)


def build_plan(snapshot: str):
    if not re.fullmatch(r"\d{8}T\d{6}Z", snapshot, re.ASCII):
        raise ValueError("Choose a Debian snapshot timestamp in YYYYMMDDTHHMMSSZ format")
    captured = datetime.strptime(snapshot, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    archive = "https://snapshot.debian.org/archive"
    mirror = f"{archive}/debian/{snapshot}/"
    security = f"{archive}/debian-security/{snapshot}/"
    return {
        "snapshot": snapshot,
        "source_date_epoch": int(captured.timestamp()),
        "configure_args": [
            "--mirror-bootstrap", mirror, "--mirror-chroot", mirror, "--mirror-chroot-security", security,
            "--mirror-binary", "https://deb.debian.org/debian/",
            "--mirror-binary-security", "https://deb.debian.org/debian-security/",
            "--security", "true", "--updates", "false", "--backports", "false",
            "--apt-secure", "true", "--apt-indices", "false",
            "--apt-options", "--yes -o Acquire::Check-Valid-Until=false",
        ],
    }


def check_host(directory: Path):
    if sys.platform != "linux" or platform.machine() != "x86_64":
        raise ValueError("The image build requires an authorized Debian 13 amd64 host")
    release = platform.freedesktop_os_release()
    if release.get("ID") != "debian" or release.get("VERSION_CODENAME") != "trixie":
        raise ValueError("The image build requires Debian 13 Trixie")
    if os.geteuid() != 0:
        raise ValueError("Run the build with live-build privileges inside the isolated build host")
    if not directory.parent.is_dir() or shutil.disk_usage(directory.parent).free < RESERVE_BYTES:
        raise ValueError("The build parent must exist and have at least 10 GiB free")
    missing = [tool for tool in TOOLS if not shutil.which(tool, path=SYSTEM_PATH)]
    if missing:
        raise ValueError("Missing build tools: " + ", ".join(missing))


def file_digest(path: Path):
    if not stat.S_ISREG(path.lstat().st_mode) or path.stat().st_size == 0:
        raise ValueError(f"Expected a nonempty regular build file: {path.name}")
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def boot_modes(report: str):
    modes = sorted(set(BOOT_ENTRY.findall(report)))
    if modes != ["BIOS", "UEFI"]:
        raise ValueError("The ISO must contain bootable BIOS and UEFI catalog entries")
    return modes


def record_evidence(directory: Path, report: str, inputs: dict):
    iso = directory / ISO_NAME
    outputs = {iso.name: file_digest(iso)}
    packages = directory / "chroot.packages.live"
    outputs[packages.name] = file_digest(packages)
    modes = boot_modes(report)
    report_path = directory / "el-torito.txt"
    with report_path.open("x", encoding="utf-8") as stream:
        stream.write(report)
    outputs[report_path.name] = file_digest(report_path)
    return {**inputs, "boot_catalog": modes, "sha256": outputs}


def build(directory: Path, plan: dict):
    check_host(directory)
    validate_layout()
    source_hashes = stage(directory)
    # A root build runs trusted tools using the host's standard executable paths.
    env = {"PATH": SYSTEM_PATH, "LC_ALL": "C.UTF-8", "TZ": "UTC",
           "SOURCE_DATE_EPOCH": str(plan["source_date_epoch"])}
    versions = subprocess.check_output(
        ["dpkg-query", "-W", "-f", "${Package}\t${Version}\n",
         "live-build", "debootstrap", "debian-archive-keyring", "xorriso"],
        env=env, cwd=directory, text=True, timeout=15,
    ).splitlines()
    inputs = {"plan": plan, "build_tools": sorted(versions), "staged_sha256": source_hashes}
    (directory / "build-inputs.json").write_text(json.dumps(inputs, indent=2) + "\n", encoding="utf-8")
    commands = [["/bin/sh", "./configure.sh", *plan["configure_args"]], ["lb", "build"]]
    with (directory / "build.log").open("x", encoding="utf-8") as log:
        for command in commands:
            log.write(shlex.join(command) + "\n")
            log.flush()
            subprocess.run(command, env=env, cwd=directory, stdout=log, stderr=subprocess.STDOUT, check=True)
    iso = directory / ISO_NAME
    if not iso.is_file() or iso.is_symlink():
        raise ValueError("Live-build did not produce the expected regular ISO")
    report = subprocess.check_output(
        ["xorriso", "-indev", str(iso), "-report_el_torito", "plain"],
        env=env, cwd=directory, text=True, timeout=60,
    )
    evidence = record_evidence(directory, report, inputs)
    (directory / "build-evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, help="Debian snapshot timestamp in YYYYMMDDTHHMMSSZ format")
    parser.add_argument("--build", type=Path, help="Build inside this new directory on the authorized host")
    args = parser.parse_args()
    try:
        plan = build_plan(args.snapshot)
        result = build(args.build.absolute(), plan) if args.build else plan
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
