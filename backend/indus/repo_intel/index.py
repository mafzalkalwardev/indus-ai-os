"""Directory-tree indexing with incremental updates."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path

from indus.repo_intel.classify import classify_role, detect_language
from indus.repo_intel.exclude import is_excluded_dir, is_excluded_file
from indus.repo_intel.symbols import Symbol, extract_symbols

MAX_FILE_BYTES = 256 * 1024
MAX_FILES = 4000


@dataclass
class FileRecord:
    path: str
    language: str
    role: str
    size: int
    sha256: str
    symbols: list[dict] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RepoIndex:
    root: str
    files: list[FileRecord]
    languages: dict[str, int]
    tests: list[str]
    configs: list[str]
    docs: list[str]
    truncated: bool = False

    def to_dict(self) -> dict:
        return {
            "root": self.root,
            "files": [item.to_dict() for item in self.files],
            "languages": self.languages,
            "tests": self.tests,
            "configs": self.configs,
            "docs": self.docs,
            "truncated": self.truncated,
        }

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "RepoIndex":
        data = json.loads(path.read_text(encoding="utf-8"))
        files = [FileRecord(**item) for item in data["files"]]
        return cls(
            root=data["root"],
            files=files,
            languages=data["languages"],
            tests=data["tests"],
            configs=data["configs"],
            docs=data["docs"],
            truncated=data.get("truncated", False),
        )


def build_index(root: Path, *, max_files: int = MAX_FILES) -> RepoIndex:
    root = root.resolve()
    records: list[FileRecord] = []
    languages: dict[str, int] = {}
    tests: list[str] = []
    configs: list[str] = []
    docs: list[str] = []
    truncated = False

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative_parts = path.relative_to(root).parts
        if any(is_excluded_dir(part) for part in relative_parts[:-1]):
            continue
        relative = path.relative_to(root).as_posix()
        if is_excluded_file(relative):
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size > MAX_FILE_BYTES:
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        digest = hashlib.sha256(raw).hexdigest()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        language = detect_language(relative)
        role = classify_role(relative)
        symbols = extract_symbols(relative, text, language)
        imports = [item.name for item in symbols if item.kind == "import"]
        record = FileRecord(
            path=relative,
            language=language,
            role=role,
            size=size,
            sha256=digest,
            symbols=[item.to_dict() for item in symbols if item.kind != "import"],
            imports=imports,
        )
        records.append(record)
        languages[language] = languages.get(language, 0) + 1
        if role == "test":
            tests.append(relative)
        elif role == "configuration":
            configs.append(relative)
        elif role == "documentation":
            docs.append(relative)
        if len(records) >= max_files:
            truncated = True
            break

    return RepoIndex(
        root=str(root),
        files=records,
        languages=languages,
        tests=tests,
        configs=configs,
        docs=docs,
        truncated=truncated,
    )


def incremental_update(index: RepoIndex, root: Path, changed_paths: list[str]) -> RepoIndex:
    """Re-index specific relative paths and merge into an existing index."""
    root = root.resolve()
    by_path = {item.path: item for item in index.files}
    for relative in changed_paths:
        if is_excluded_file(relative):
            by_path.pop(relative, None)
            continue
        path = root / relative
        if not path.is_file():
            by_path.pop(relative, None)
            continue
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            by_path.pop(relative, None)
            continue
        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="ignore")
        language = detect_language(relative)
        role = classify_role(relative)
        symbols = extract_symbols(relative, text, language)
        by_path[relative] = FileRecord(
            path=relative,
            language=language,
            role=role,
            size=size,
            sha256=hashlib.sha256(raw).hexdigest(),
            symbols=[item.to_dict() for item in symbols if item.kind != "import"],
            imports=[item.name for item in symbols if item.kind == "import"],
        )
    files = sorted(by_path.values(), key=lambda item: item.path)
    languages: dict[str, int] = {}
    tests: list[str] = []
    configs: list[str] = []
    docs: list[str] = []
    for item in files:
        languages[item.language] = languages.get(item.language, 0) + 1
        if item.role == "test":
            tests.append(item.path)
        elif item.role == "configuration":
            configs.append(item.path)
        elif item.role == "documentation":
            docs.append(item.path)
    return RepoIndex(str(root), files, languages, tests, configs, docs, index.truncated)
