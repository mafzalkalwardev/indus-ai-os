"""Relevant source retrieval with context-window budgeting."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from indus.repo_intel.index import RepoIndex


@dataclass(frozen=True)
class RetrievalBudget:
    max_files: int = 8
    max_chars: int = 12000
    max_per_file_chars: int = 4000


@dataclass
class RetrievedChunk:
    path: str
    score: float
    content: str
    reason: str


def _tokenize(text: str) -> set[str]:
    return {token.casefold() for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", text)}


def score_file(query: str, record_path: str, symbols: list[dict], imports: list[str]) -> float:
    tokens = _tokenize(query)
    if not tokens:
        return 0.0
    hay = _tokenize(record_path.replace("/", " ").replace("_", " ").replace("-", " "))
    hay |= _tokenize(" ".join(symbol.get("name", "") for symbol in symbols))
    hay |= _tokenize(" ".join(imports))
    overlap = tokens & hay
    path_bonus = 0.5 if any(token in record_path.casefold() for token in tokens) else 0.0
    return float(len(overlap)) + path_bonus


def retrieve_relevant(
    index: RepoIndex,
    query: str,
    root: Path,
    budget: RetrievalBudget | None = None,
) -> list[RetrievedChunk]:
    budget = budget or RetrievalBudget()
    scored: list[tuple[float, str, list[dict]]] = []
    for record in index.files:
        if record.role == "documentation" and "doc" not in query.casefold():
            # Prefer source/tests unless docs requested.
            weight = 0.5
        else:
            weight = 1.0
        value = weight * score_file(query, record.path, record.symbols, record.imports)
        if value > 0:
            scored.append((value, record.path, record.symbols))
    scored.sort(key=lambda item: (-item[0], item[1]))

    chunks: list[RetrievedChunk] = []
    total = 0
    for value, relative, symbols in scored[: budget.max_files * 2]:
        if len(chunks) >= budget.max_files or total >= budget.max_chars:
            break
        path = root / relative
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        excerpt = text[: budget.max_per_file_chars]
        if total + len(excerpt) > budget.max_chars:
            excerpt = excerpt[: max(0, budget.max_chars - total)]
        if not excerpt:
            break
        reason = "symbol/path overlap"
        if symbols:
            reason += f"; symbols={[item.get('name') for item in symbols[:5]]}"
        chunks.append(RetrievedChunk(relative, value, excerpt, reason))
        total += len(excerpt)
    return chunks
