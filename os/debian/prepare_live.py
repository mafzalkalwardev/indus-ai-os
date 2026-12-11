"""Stage or verify the Debian live-build inputs without touching disk devices."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

FILES = {
    "packages.list.chroot": "config/package-lists/indus.list.chroot",
    "indus-diagnose.sh": "config/includes.chroot/usr/local/bin/indus-diagnose",
    "indus-runtime.sh": "config/includes.chroot/usr/local/bin/indus-runtime",
    "install-runtime.sh": "config/includes.chroot/usr/local/bin/indus-install-runtime",
    "indus.desktop": "config/includes.chroot/usr/share/applications/indus.desktop",
    "live-branding.txt": "config/includes.chroot/usr/share/indus/ABOUT.txt",
}
EXECUTABLES = {"indus-diagnose.sh", "indus-runtime.sh", "install-runtime.sh"}


def validate_layout():
    layout = json.loads((HERE / "storage-layout.json").read_text(encoding="utf-8"))
    partitions = layout["partitions"]
    if layout["table"] != "GPT" or [item["format"] for item in partitions] != ["FAT32", "ext4", "NTFS"]:
        raise ValueError("Storage roles must use GPT, FAT32, ext4 and NTFS")
    if [item["role"] for item in partitions] != ["efi", "system", "shared"]:
        raise ValueError("Unexpected storage roles")
    return layout


def build_inputs():
    for source, target in FILES.items():
        yield HERE / source, target, source in EXECUTABLES
    yield ROOT / "branding" / "logo.svg", "config/includes.chroot/usr/share/pixmaps/indus.svg", False
    yield HERE / "storage-layout.json", "config/includes.chroot/usr/share/indus/storage-layout.json", False
    yield HERE / "configure.sh", "configure.sh", True


def checksums(directory: Path):
    try:
        root_info = directory.lstat()
    except OSError as error:
        raise ValueError("Expected a regular staging directory") from error
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    if (not stat.S_ISDIR(root_info.st_mode) or stat.S_ISLNK(root_info.st_mode)
            or getattr(root_info, "st_file_attributes", 0) & reparse):
        raise ValueError("Expected a regular staging directory")
    root = directory.resolve()
    hashes = {}
    for source, target, _ in build_inputs():
        expected = hashlib.sha256(input_bytes(source)).hexdigest()
        parts = Path(target).parts
        if Path(target).is_absolute() or not parts or any(part in {"", ".", ".."} for part in parts):
            raise ValueError(f"Invalid staged build input path: {target}")
        current = root
        for index, part in enumerate(parts):
            current = current / part
            try:
                info = current.lstat()
            except OSError as error:
                raise ValueError(f"Missing regular build input: {target}") from error
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & reparse:
                raise ValueError(f"Build input contains a link or reparse point: {target}")
            is_leaf = index == len(parts) - 1
            if (not is_leaf and not stat.S_ISDIR(info.st_mode)) or (is_leaf and not stat.S_ISREG(info.st_mode)):
                raise ValueError(f"Missing regular build input: {target}")
            if not current.resolve().is_relative_to(root):
                raise ValueError(f"Build input is outside the staging directory: {target}")
        if hashlib.sha256(current.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Build input does not match checkout: {target}")
        hashes[target] = expected
    return hashes


def input_bytes(source: Path):
    return source.read_bytes().replace(b"\r\n", b"\n")


def stage(directory: Path):
    directory.mkdir()
    for source, target, executable in build_inputs():
        destination = directory / target
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(input_bytes(source))
        if executable:
            destination.chmod(0o755)
    return checksums(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--stage", type=Path, help="Create a new live-build staging directory")
    group.add_argument("--verify", type=Path, help="Verify a staged build against the checkout")
    args = parser.parse_args()
    try:
        layout = validate_layout()
        directory = args.stage or args.verify
        hashes = stage(directory) if args.stage else checksums(directory)
        shell = shutil.which("sh") if sys.platform == "linux" else None
        if shell:
            for _, target, executable in build_inputs():
                if executable:
                    subprocess.run([shell, "-n", directory / target], check=True, timeout=10)
        print(json.dumps({"layout": layout, "sha256": hashes, "shell_syntax_checked": bool(shell)}, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
