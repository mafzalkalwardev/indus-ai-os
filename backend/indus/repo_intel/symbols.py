"""Lightweight deterministic symbol extraction (Python AST + regex fallbacks)."""

from __future__ import annotations

import ast
from dataclasses import asdict, dataclass
import re


@dataclass(frozen=True)
class Symbol:
    name: str
    kind: str  # function | class | import
    line: int
    detail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


_JS_FN = re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_][\w]*)", re.M)
_JS_CLASS = re.compile(r"^\s*(?:export\s+)?class\s+([A-Za-z_][\w]*)", re.M)
_JS_IMPORT = re.compile(r"^\s*import\s+.+\s+from\s+['\"]([^'\"]+)['\"]", re.M)


def extract_python_symbols(source: str) -> list[Symbol]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    symbols: list[Symbol] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append(Symbol(node.name, "function", node.lineno))
        elif isinstance(node, ast.ClassDef):
            symbols.append(Symbol(node.name, "class", node.lineno))
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.append(Symbol(child.name, "function", child.lineno, detail=node.name))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                symbols.append(Symbol(alias.name, "import", node.lineno))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            symbols.append(Symbol(module or ".", "import", node.lineno, detail="from"))
    return symbols


def extract_javascript_symbols(source: str) -> list[Symbol]:
    symbols: list[Symbol] = []
    for match in _JS_FN.finditer(source):
        symbols.append(Symbol(match.group(1), "function", source[: match.start()].count("\n") + 1))
    for match in _JS_CLASS.finditer(source):
        symbols.append(Symbol(match.group(1), "class", source[: match.start()].count("\n") + 1))
    for match in _JS_IMPORT.finditer(source):
        symbols.append(Symbol(match.group(1), "import", source[: match.start()].count("\n") + 1))
    return symbols


def extract_symbols(relative: str, source: str, language: str) -> list[Symbol]:
    if language == "python":
        return extract_python_symbols(source)
    if language in {"javascript", "typescript"}:
        return extract_javascript_symbols(source)
    return []
