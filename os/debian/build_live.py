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
from uuid import uuid4

from prepare_live import stage, validate_layout


RESERVE_BYTES = 10 * 1024**3
TOOLS = ("lb", "debootstrap", "dpkg-query", "xorriso")
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
ISO_NAME = "indus-live-amd64.hybrid.iso"
BUILD_OUTPUTS = (ISO_NAME, "chroot.packages.live", "el-torito.txt")
BUILD_INPUTS = ("plan", "build_tools", "staged_sha256")
BUILD_ID = "build_id"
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
            "--mirror-binary", mirror, "--mirror-binary-security", security,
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


def read_build_evidence(directory: Path):
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    try:
        info = directory.lstat()
    except OSError as error:
        raise ValueError("Expected a regular build directory") from error
    if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & reparse):
        raise ValueError("Expected a regular build directory")
    evidence_path = directory / "build-evidence.json"
    try:
        file_digest(evidence_path)
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError("Build evidence is missing or invalid") from error
    if not isinstance(evidence, dict):
        raise ValueError("Build evidence is missing or invalid")
    if (not isinstance(evidence.get("plan"), dict)
            or not isinstance(evidence.get("build_tools"), list)
            or not evidence["build_tools"]
            or not all(isinstance(value, str) for value in evidence["build_tools"])
            or not isinstance(evidence.get(BUILD_ID), str)
            or not re.fullmatch(r"[0-9a-f]{32}", evidence[BUILD_ID])
            or not isinstance(evidence.get("staged_sha256"), dict)
            or not evidence["staged_sha256"]
            or any(not isinstance(name, str) or not isinstance(digest, str)
                   or not re.fullmatch(r"[0-9a-f]{64}", digest)
                   for name, digest in evidence["staged_sha256"].items())):
        raise ValueError("Build evidence inputs are incomplete")
    input_path = directory / "build-inputs.json"
    try:
        file_digest(input_path)
        recorded_inputs = json.loads(input_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError("Build input record is missing or invalid") from error
    recorded_keys = {*BUILD_INPUTS, BUILD_ID}
    if (not isinstance(recorded_inputs, dict) or set(recorded_inputs) != recorded_keys
            or any(recorded_inputs.get(key) != evidence[key] for key in recorded_keys)):
        raise ValueError("Build evidence does not match its input record")
    if evidence.get("boot_catalog") != ["BIOS", "UEFI"]:
        raise ValueError("Build evidence does not contain bootable BIOS and UEFI entries")
    recorded = evidence.get("sha256")
    if not isinstance(recorded, dict) or set(recorded) != set(BUILD_OUTPUTS):
        raise ValueError("Build evidence outputs are incomplete")
    report_path = directory / "el-torito.txt"
    file_digest(report_path)
    report = report_path.read_text(encoding="utf-8")
    if boot_modes(report) != evidence["boot_catalog"]:
        raise ValueError("Recorded boot catalog does not match the ISO report")
    actual = {name: file_digest(directory / name) for name in BUILD_OUTPUTS}
    if recorded != actual:
        raise ValueError("Build evidence does not match its output files")
    return evidence, actual


def compare_builds(first: Path, second: Path):
    if first.resolve() == second.resolve():
        raise ValueError("Build directories must be different")
    first_evidence, first_hashes = read_build_evidence(first)
    second_evidence, second_hashes = read_build_evidence(second)
    if first_evidence[BUILD_ID] == second_evidence[BUILD_ID]:
        raise ValueError("Build IDs are not distinct; create two separate builds")
    differences = [key for key in BUILD_INPUTS if first_evidence[key] != second_evidence[key]]
    if differences:
        raise ValueError("Build inputs differ: " + ", ".join(differences))
    differing_outputs = [name for name in BUILD_OUTPUTS if first_hashes[name] != second_hashes[name]]
    if differing_outputs:
        raise ValueError("Build output hashes differ: " + ", ".join(differing_outputs))
    return {"result": "reproducible", "boot_catalog": first_evidence["boot_catalog"],
            "sha256": first_hashes}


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
    inputs = {"plan": plan, "build_tools": sorted(versions), "staged_sha256": source_hashes,
              BUILD_ID: uuid4().hex}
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
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--snapshot", help="Debian snapshot timestamp in YYYYMMDDTHHMMSSZ format")
    mode.add_argument("--compare", nargs=2, type=Path, metavar=("FIRST_BUILD", "SECOND_BUILD"),
                      help="Verify and compare two preserved build directories")
    parser.add_argument("--build", type=Path, help="Build inside this new directory on the authorized host")
    args = parser.parse_args()
    try:
        if args.compare:
            if args.build:
                parser.error("--build can only be used with --snapshot")
            result = compare_builds(*args.compare)
        else:
            plan = build_plan(args.snapshot)
            result = build(args.build.absolute(), plan) if args.build else plan
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
