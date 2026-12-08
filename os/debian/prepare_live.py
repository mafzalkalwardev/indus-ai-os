"""Stage or verify the Debian live-build inputs without touching disk devices."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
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
    hashes = {}
    for source, target, _ in build_inputs():
        expected = hashlib.sha256(input_bytes(source)).hexdigest()
        current = directory / target
        if not current.is_file() or current.is_symlink():
            raise ValueError(f"Missing regular build input: {target}")
        if hashlib.sha256(current.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Build input does not match checkout: {target}")
        hashes[target] = expected
    return hashes


def input_bytes(source: Path):
    contents = source.read_bytes()
    return contents.replace(b"\r\n", b"\n") if source.suffix == ".sh" else contents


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
        directory = (args.stage or args.verify).resolve()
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
