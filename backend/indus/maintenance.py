"""Offline extension and release maintenance with pinned staged artifacts."""

import argparse
import hashlib
import importlib.metadata as metadata
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Literal
import zipfile

from pydantic import BaseModel, ConfigDict, Field

from indus.config import load_config, resolve_home
from indus.inference.manifest import Manifest, Model, load_manifest
from indus.lifecycle import runtime_lock

CHANNEL = Literal["stable", "beta", "development"]
VERSION = r"^[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}(?:rc[0-9]{1,4})?$"
IDENTIFIER = r"^[a-z][a-z0-9_-]{1,63}$"
DIGEST = r"^[a-f0-9]{64}$"
MAX_ARCHIVE = 16 * 1024**2
MAX_EXPANDED = 64 * 1024**2
RUNTIME_API = 1
REQUIRED = {"backend/indus/main.py", "backend/indus/__main__.py", "frontend/dist/index.html", "requirements.txt"}
WORKER = """import json, sys
data = json.load(sys.stdin)
text = data["text"]
operation = data["operation"]
if operation == "upper":
    output = text.upper()
elif operation == "lower":
    output = text.lower()
elif operation == "trim":
    output = text.strip()
elif operation == "count":
    output = str(len(text))
else:
    raise ValueError("Unsupported operation")
json.dump(output, sys.stdout, ensure_ascii=True)
"""


class MaintenanceError(ValueError):
    pass


class Format(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PluginTest(Format):
    input: str = Field(max_length=4000)
    expected: str = Field(max_length=12000)


class Plugin(Format):
    id: str = Field(pattern=IDENTIFIER)
    name: str = Field(min_length=1, max_length=80)
    version: str = Field(pattern=VERSION)
    channel: CHANNEL
    runtime_api: int
    capability: Literal["text.transform", "text.statistics"]
    operation: Literal["upper", "lower", "trim", "count"]
    tests: list[PluginTest] = Field(min_length=1, max_length=12)


class Release(Format):
    version: str = Field(pattern=VERSION)
    channel: CHANNEL
    runtime_api: int
    files: dict[str, str] = Field(min_length=1, max_length=600)


def sha(data: bytes):
    return hashlib.sha256(data).hexdigest()


def file_sha(path: Path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def require_digest(expected: str):
    if not re.fullmatch(DIGEST, expected):
        raise MaintenanceError("Expected a lowercase SHA-256 digest")


def publish(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as target:
            temporary = Path(target.name)
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_candidate(path: Path, expected: str, limit: int):
    require_digest(expected)
    with path.open("rb") as source:
        data = source.read(limit + 1)
    if len(data) > limit or sha(data) != expected:
        raise MaintenanceError("Candidate exceeds its size limit or failed checksum validation")
    return data


def plugin_worker(operation, text):
    inputs = json.dumps({"operation": operation, "text": text})
    with TemporaryDirectory(prefix="indus-plugin-") as empty:
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-c", WORKER], cwd=empty, input=inputs,
            encoding="utf-8", capture_output=True, timeout=4, check=True,
        )
    return json.loads(result.stdout)


def check_plugin(data: bytes):
    plugin = Plugin.model_validate_json(data)
    capability = "text.statistics" if plugin.operation == "count" else "text.transform"
    if plugin.runtime_api != RUNTIME_API or plugin.capability != capability:
        raise MaintenanceError("Plugin format or capability is incompatible")
    for fixture in plugin.tests:
        if plugin_worker(plugin.operation, fixture.input) != fixture.expected:
            raise MaintenanceError("Plugin fixture failed")
    return plugin


def safe_member(name: str):
    path = PurePosixPath(name)
    reserved = {"CON", "PRN", "AUX", "NUL"} | {
        prefix + str(index) for prefix in ("COM", "LPT") for index in range(1, 10)
    }
    if path.as_posix() != name or not all(
        re.fullmatch(r"[A-Za-z0-9._-]{1,120}", part) and part not in {".", ".."} and not part.endswith(".")
        and part.split(".", 1)[0].upper() not in reserved for part in path.parts
    ):
        return False
    return any(name.startswith(prefix) for prefix in (
        "backend/indus/", "frontend/dist/", "launchers/", "docs/", "branding/", "config/", "os/",
    )) or name in {"requirements.txt", "README.md", "CHANGELOG.md", "pyproject.toml", "THIRD_PARTY_NOTICES.md"}


def candidate_files(data: bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            members = package.infolist()
            names = [entry.filename for entry in members]
            if not names or len(names) > 601 or len(names) != len({entry.casefold() for entry in names}):
                raise MaintenanceError("Release archive has duplicate paths or too many entries")
            if sum(entry.file_size for entry in members) > MAX_EXPANDED:
                raise MaintenanceError("Release expands beyond the size limit")
            for entry in members:
                if (
                    entry.is_dir() or stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1
                    or (entry.filename != "release-manifest.json" and not safe_member(entry.filename))
                ):
                    raise MaintenanceError("Release contains an invalid path or archive entry")
            if package.getinfo("release-manifest.json").file_size > 128 * 1024:
                raise MaintenanceError("Release manifest exceeds its size limit")
            release = Release.model_validate_json(package.read("release-manifest.json"))
            if release.runtime_api != RUNTIME_API or not REQUIRED.issubset(release.files):
                raise MaintenanceError("Release does not satisfy runtime compatibility")
            if set(names) != {*release.files, "release-manifest.json"}:
                raise MaintenanceError("Release file list does not match its manifest")
            for name, digest in release.files.items():
                contents = package.read(name)
                if sha(contents) != digest:
                    raise MaintenanceError("Release payload did not match its manifest")
                if name.endswith(".py"):
                    compile(contents, name, "exec", dont_inherit=True)
            return release
    except (KeyError, zipfile.BadZipFile, SyntaxError, RuntimeError) as error:
        raise MaintenanceError("Release archive could not be validated") from error


class Maintenance:
    def __init__(self, data: Path):
        self.root = data / "maintenance"
        self.registry = self.root / "registry.json"

    def state(self):
        try:
            return json.loads(self.registry.read_bytes())
        except FileNotFoundError:
            return {"plugins": {}, "releases": {}, "active": None, "previous": None, "staged_plugins": {}}

    def write_state(self, value):
        publish(self.registry, json.dumps(value, indent=2).encode("utf-8"))

    def artifact(self, expected, suffix):
        require_digest(expected)
        return self.root / "artifacts" / (expected + suffix)

    def stage(self, kind, path, digest):
        state = self.state()
        if kind == "plugin":
            data = read_candidate(path, digest, 128 * 1024)
            entry = check_plugin(data)
            current = state["plugins"].get(entry.id)
            if current and current["capability"] != entry.capability:
                raise MaintenanceError("An update cannot expand plugin permissions")
            suffix = ".json"
            state["staged_plugins"][digest] = entry.model_dump(exclude={"tests"})
        else:
            data = read_candidate(path, digest, MAX_ARCHIVE)
            entry = candidate_files(data)
            suffix = ".zip"
            state["releases"][digest] = entry.model_dump(exclude={"files"})
        target = self.artifact(digest, suffix)
        publish(target, data)
        self.write_state(state)
        return entry.model_dump(exclude={"tests", "files"})

    def activate(self, kind, digest):
        state = self.state()
        if kind == "plugin":
            if digest not in state["staged_plugins"]:
                raise MaintenanceError("Plugin digest was not staged")
            plugin = check_plugin(read_candidate(self.artifact(digest, ".json"), digest, 128 * 1024))
            previous = state["plugins"].get(plugin.id)
            if previous and previous["capability"] != plugin.capability:
                raise MaintenanceError("An update cannot expand plugin permissions")
            if previous and previous["digest"] == digest:
                return
            prior = ({"digest": previous["digest"], "channel": previous["channel"],
                      "version": previous["version"], "name": previous["name"],
                      "capability": previous["capability"]} if previous else None)
            state["plugins"][plugin.id] = {**plugin.model_dump(exclude={"tests", "operation", "runtime_api"}),
                                          "digest": digest, "previous": prior}
        else:
            if digest not in state["releases"]:
                raise MaintenanceError("Release digest was not staged")
            self.prepare_release(digest)
            if state["active"] == digest:
                return
            state["previous"], state["active"] = state["active"], digest
        self.write_state(state)

    def rollback(self, kind, identifier=None):
        state = self.state()
        if kind == "plugin":
            current = state["plugins"].get(identifier)
            if not current or not current["previous"]:
                raise MaintenanceError("No previous plugin version is available")
            previous = current["previous"]
            read_candidate(self.artifact(previous["digest"], ".json"), previous["digest"], 128 * 1024)
            state["plugins"][identifier] = {**previous, "previous": {
                key: value for key, value in current.items() if key != "previous"
            }}
        else:
            if state["previous"] is None:
                raise MaintenanceError("No previous release is available")
            self.prepare_release(state["previous"])
            state["active"], state["previous"] = state["previous"], state["active"]
        self.write_state(state)

    def run_plugin(self, identifier, text):
        selected = self.state()["plugins"].get(identifier)
        if selected is None:
            raise MaintenanceError("Plugin is not active")
        digest = selected["digest"]
        artifact = read_candidate(self.artifact(digest, ".json"), digest, 128 * 1024)
        return plugin_worker(Plugin.model_validate_json(artifact).operation, text)

    def prepare_release(self, digest):
        archive = read_candidate(self.artifact(digest, ".zip"), digest, MAX_ARCHIVE)
        manifest = candidate_files(archive)
        directory = self.root / "releases"
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / digest
        if target.is_symlink() or target.is_junction():
            raise MaintenanceError("Release directory cannot be a link")
        if not target.exists():
            with TemporaryDirectory(dir=directory, prefix="stage-") as temporary:
                source = Path(temporary) / "candidate"
                source.mkdir()
                with zipfile.ZipFile(io.BytesIO(archive)) as package:
                    for name in manifest.files:
                        output = source / name
                        output.parent.mkdir(parents=True, exist_ok=True)
                        output.write_bytes(package.read(name))
                source.rename(target)
        actual = set()
        for entry in target.rglob("*"):
            if entry.is_symlink() or entry.is_junction():
                raise MaintenanceError("Release contains an unexpected link")
            if entry.is_file():
                actual.add(entry.relative_to(target).as_posix())
        if actual != set(manifest.files):
            raise MaintenanceError("Staged software contains missing or unexpected files")
        for name, expected in manifest.files.items():
            path = target / name
            if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(target.resolve()):
                raise MaintenanceError("Release file is missing or outside its staged directory")
            if file_sha(path) != expected:
                raise MaintenanceError("Staged software files changed after validation")
        return target


def dependencies(candidate: Path):
    for line in (candidate / "requirements.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        value = re.fullmatch(r'([A-Za-z0-9_.-]+)==([A-Za-z0-9_.-]+)(?:; sys_platform == "(win32)")?', line)
        if not value:
            raise MaintenanceError("Candidate requirements are not pinned in the expected format")
        name, version, windows = value.groups()
        if windows and sys.platform != windows:
            continue
        if metadata.version(name) != version:
            raise MaintenanceError(f"Candidate requires {name} {version} in the prepared Python environment")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    stage = commands.add_parser("stage")
    stage.add_argument("kind", choices=("plugin", "release"))
    stage.add_argument("artifact", type=Path)
    stage.add_argument("--sha256", required=True)
    activate = commands.add_parser("activate")
    activate.add_argument("kind", choices=("plugin", "release"))
    activate.add_argument("sha256")
    rollback = commands.add_parser("rollback")
    rollback.add_argument("kind", choices=("plugin", "release"))
    rollback.add_argument("--id")
    model = commands.add_parser("verify-model")
    model.add_argument("id")
    model.add_argument("--sha256", required=True)
    register = commands.add_parser("register-model")
    register.add_argument("id")
    register.add_argument("artifact", type=Path)
    register.add_argument("--sha256", required=True)
    register.add_argument("--license", required=True)
    register.add_argument("--endpoint", required=True)
    register.add_argument("--context", type=int, default=512)
    register.add_argument("--kv-bytes-per-token", type=int, required=True)
    register.add_argument("--chat-template", choices=("plain", "qwen2.5", "llama2", "llama3"), default="plain")
    commands.add_parser("status")
    commands.add_parser("start-active")
    args = parser.parse_args()
    try:
        home = resolve_home(args.home)
        data = load_config(home).data_path(home)
        manager = Maintenance(data)
        if args.command == "status":
            print(json.dumps(manager.state(), indent=2))
            return
        candidate = None
        with runtime_lock(data):
            if args.command == "stage":
                print(json.dumps(manager.stage(args.kind, args.artifact, args.sha256), indent=2))
            elif args.command == "activate":
                manager.activate(args.kind, args.sha256)
            elif args.command == "rollback":
                manager.rollback(args.kind, args.id)
            elif args.command == "verify-model":
                model = next((item for item in load_manifest(home).models if item.id == args.id), None)
                if model is None:
                    raise MaintenanceError("Model ID is not configured")
                path = (home / model.artifact).resolve()
                require_digest(args.sha256)
                estimate = model.estimated_ram(path)
                if file_sha(path) != args.sha256:
                    raise MaintenanceError("Model artifact checksum mismatch")
                print(json.dumps({"id": args.id, "sha256": args.sha256, "estimated_ram": estimate}))
            elif args.command == "register-model":
                require_digest(args.sha256)
                artifact = (home / args.artifact).resolve()
                if not artifact.is_relative_to(home / "models") and not artifact.is_relative_to(data):
                    raise MaintenanceError("Place approved weights in the portable models or runtime storage first")
                model = Model(id=args.id, artifact=os.path.relpath(artifact, home), endpoint=args.endpoint,
                              context_tokens=args.context, kv_bytes_per_token=args.kv_bytes_per_token,
                              runtime_overhead_bytes=256 * 1024**2, chat_template=args.chat_template,
                              license=args.license, sha256=args.sha256)
                estimate = model.estimated_ram(artifact)
                if file_sha(artifact) != args.sha256:
                    raise MaintenanceError("Model artifact checksum mismatch")
                existing = load_manifest(home).models
                manifest = Manifest(models=[*existing, model])
                publish(home / "config" / "models.json", manifest.model_dump_json(indent=2).encode("utf-8"))
                print(json.dumps({"id": args.id, "estimated_ram": estimate}))
            elif args.command == "start-active":
                digest = manager.state()["active"]
                if not digest:
                    raise MaintenanceError("No staged release is active")
                candidate = manager.prepare_release(digest)
                dependencies(candidate)
        if candidate is not None:
            command = [sys.executable, "-I", "-B", "-c",
                       "import sys; sys.path.insert(0, sys.argv.pop(1)); from indus.main import main; main()",
                       str(candidate / "backend"), "--home", str(home), "serve"]
            if sys.platform == "linux":
                os.execv(sys.executable, command)
            raise SystemExit(subprocess.call(command))
    except (OSError, ValueError, metadata.PackageNotFoundError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Maintenance failed: {error}\n")


if __name__ == "__main__":
    main()
