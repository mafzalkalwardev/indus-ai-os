"""Build a deterministic source and dashboard release candidate."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LICENSES = {
    "react": "react/LICENSE", "react-dom": "react-dom/LICENSE",
    "inter": "@fontsource/inter/LICENSE", "jetbrains-mono": "@fontsource/jetbrains-mono/LICENSE",
}
FILES = {
    "README.md", "CHANGELOG.md", "THIRD_PARTY_NOTICES.md", "pyproject.toml", "requirements.txt",
    "config/runtime-defaults.json", "config/model-policy.json", "config/release.json",
    "branding/logo.svg", "branding/brand-guidelines.md", "launchers/windows/start.ps1",
    "launchers/linux/start.sh", "docs/ARCHITECTURE.md", "docs/BOOTABLE_OS.md", "docs/INTEGRATIONS.md",
    "docs/MAINTENANCE.md", "docs/RECOVERY.md", "docs/SECURITY.md", "docs/TOOLS.md", "docs/RELEASE.md",
    "launchers/offline_runtime.py",
}


def digest(contents):
    return hashlib.sha256(contents).hexdigest()


def read(path):
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
        raise ValueError(f"Expected a portable regular file: {path.relative_to(ROOT)}")
    contents = path.read_bytes()
    if path.suffix in {".py", ".mjs", ".js", ".cjs", ".jsx", ".ts", ".tsx", ".css", ".html", ".map",
                       ".md", ".sh", ".ps1", ".txt", ".json", ".toml", ".svg", ".desktop", ".chroot", ""}:
        return contents.replace(b"\r\n", b"\n")
    return contents


def collect():
    frontend = ROOT / "frontend" / "dist"
    if not (frontend / "index.html").is_file() or not any((frontend / "assets").glob("*.js")):
        raise ValueError("Run the pinned frontend production build before packaging")
    files = {ROOT / path for path in FILES}
    files.update((ROOT / "backend" / "indus").rglob("*.py"))
    files.update(path for path in frontend.rglob("*") if path.is_file())
    files.update(path for path in (ROOT / "os" / "debian").iterdir() if path.is_file())
    payload = {path.relative_to(ROOT).as_posix(): read(path) for path in files}
    for name, source in LICENSES.items():
        payload[f"docs/third-party/{name}-LICENSE.txt"] = read(ROOT / "frontend" / "node_modules" / source)
    browser_worker = ROOT / "frontend" / "tool-browser.mjs"
    payload["launchers/browser/tool-browser.mjs"] = read(browser_worker)
    playwright = ROOT / "frontend" / "node_modules" / "playwright-core"
    pinned = json.loads(read(ROOT / "frontend" / "package-lock.json"))["packages"]["node_modules/playwright-core"]
    installed = json.loads(read(playwright / "package.json"))
    if installed["name"] != "playwright-core" or installed["version"] != pinned["version"]:
        raise ValueError("Install the locked Playwright dependency before packaging")
    for path in playwright.rglob("*"):
        if path.is_file():
            target = path.relative_to(playwright).as_posix()
            payload[f"launchers/browser/node_modules/playwright-core/{target}"] = read(path)
    return payload


def archive_bytes(payload):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for name, data in sorted(payload.items()):
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_STORED)
    return buffer.getvalue()


def package():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = project["project"]["version"]
    config = json.loads((ROOT / "config" / "release.json").read_bytes())
    channel = config["channel"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:rc[0-9]+)?", version) or (
        channel not in {"stable", "beta", "development"}
    ):
        raise ValueError("Invalid release version or channel")
    payload = collect()
    if len(payload) > 600 or sum(map(len, payload.values())) > 64 * 1024**2:
        raise ValueError("Release payload exceeds its supported size")
    manifest = {"version": version, "channel": channel, "runtime_api": config["runtime_api"],
                "files": {name: digest(data) for name, data in sorted(payload.items())}}
    payload["release-manifest.json"] = json.dumps(manifest, indent=2).encode("utf-8") + b"\n"
    return f"indus-ai-os-{version}-{channel}.zip", archive_bytes(payload)


def write_once(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"An older artifact already exists at {path}; choose a new output directory")
    else:
        with path.open("xb") as stream:
            stream.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    try:
        name, data = package()
        output = args.output.resolve()
        output.mkdir(parents=True, exist_ok=True)
        target = output / name
        write_once(target, data)
        checksum = digest(data)
        write_once(target.with_suffix(".zip.sha256"), f"{checksum}  {name}\n".encode("ascii"))
        print(json.dumps({"archive": str(target), "sha256": checksum, "bytes": len(data)}))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Packaging failed: {error}\n")


if __name__ == "__main__":
    main()
