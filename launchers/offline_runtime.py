"""Prepare or install a checksum-verified INDUS Python wheelhouse."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import sysconfig
import tomllib


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "wheelhouse.json"
WHEEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,199}\.whl")
DIGEST = re.compile(r"[0-9a-f]{64}")


def sha(data: bytes):
    return hashlib.sha256(data).hexdigest()


def hash_file(path: Path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"Expected a regular file: {path.name}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def target():
    if sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 12):
        raise ValueError("Use a matching CPython 3.12 interpreter")
    return {"python": sys.implementation.cache_tag, "platform": sysconfig.get_platform()}


def pins():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    requirements = (ROOT / "requirements.txt").read_bytes().replace(b"\r\n", b"\n")
    return {
        "runtime_requirements_sha256": sha(requirements),
        "build_requirements": project["build-system"]["requires"],
    }


def run(*command, timeout=180):
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("PIP_") and key.upper() not in {"PYTHONPATH", "PYTHONHOME"}}
    env["PIP_CONFIG_FILE"] = os.devnull
    subprocess.run(command, cwd=ROOT, env=env, check=True, timeout=timeout)


def wheel_hashes(wheelhouse: Path):
    files = sorted(path for path in wheelhouse.iterdir() if path.name != MANIFEST)
    if not files or len(files) > 100 or any(not WHEEL.fullmatch(path.name) for path in files):
        raise ValueError("The wheelhouse must contain only the expected wheels and manifest")
    return {path.name: hash_file(path) for path in files}


def prepare(wheelhouse: Path):
    platform = target()
    requirements = pins()
    wheelhouse.mkdir()
    run(sys.executable, "-I", "-m", "pip", "--disable-pip-version-check", "download",
        "--index-url", "https://pypi.org/simple", "--only-binary=:all:", "--dest", wheelhouse,
        "-r", ROOT / "requirements.txt", *requirements["build_requirements"])
    manifest = {"version": 1, "target": platform, "pins": requirements, "wheels": wheel_hashes(wheelhouse)}
    payload = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    (wheelhouse / MANIFEST).write_bytes(payload)
    return {"manifest_sha256": sha(payload), "wheels": len(manifest["wheels"]), "target": platform}


def verify(wheelhouse: Path, expected: str):
    info = (wheelhouse / MANIFEST).lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 32_768:
        raise ValueError("Expected a bounded regular manifest file")
    payload = (wheelhouse / MANIFEST).read_bytes()
    if not DIGEST.fullmatch(expected) or sha(payload) != expected:
        raise ValueError("Wheelhouse manifest SHA-256 mismatch")
    manifest = json.loads(payload)
    if (manifest["version"] != 1 or manifest["target"] != target() or manifest["pins"] != pins()
            or manifest["wheels"] != wheel_hashes(wheelhouse)):
        raise ValueError("Wheelhouse does not match the interpreter, project pins or expected files")
    return manifest


def install(wheelhouse: Path, expected: str, venv: Path):
    manifest = verify(wheelhouse, expected)
    venv.mkdir()
    run(sys.executable, "-I", "-m", "venv", venv)
    python = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    pip = (python, "-I", "-m", "pip", "--disable-pip-version-check")
    local = (*pip, "install", "--no-index", "--find-links", wheelhouse, "--no-deps")
    run(*local, "--only-binary=:all:", "-r", ROOT / "requirements.txt", *manifest["pins"]["build_requirements"])
    run(*local, "--no-build-isolation", "-e", ROOT)
    run(*pip, "check")
    run(python, "-I", "-c", "from indus.main import create_app; assert create_app().title == 'INDUS AI OS'")
    return {"manifest_sha256": expected, "target": manifest["target"], "venv": str(venv)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest="operation", required=True)
    online = operations.add_parser("prepare")
    online.add_argument("wheelhouse", type=Path)
    offline = operations.add_parser("install")
    offline.add_argument("wheelhouse", type=Path)
    offline.add_argument("--manifest-sha256", required=True)
    offline.add_argument("--venv", type=Path, required=True)
    args = parser.parse_args()
    try:
        house = args.wheelhouse.absolute()
        result = (prepare(house) if args.operation == "prepare"
                  else install(house, args.manifest_sha256.lower(), args.venv.absolute()))
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
