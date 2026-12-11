"""Ingest Markdown/JSON/text into the permanent knowledge store."""

from __future__ import annotations

import json
from pathlib import Path

from indus.permanent_knowledge.store import KnowledgeStore, KnowledgeRecord
from indus.permanent_knowledge.trust import RESEARCH, TRUSTED


def _media_type(path: Path) -> str:
    suffix = path.suffix.casefold()
    return {
        ".md": "text/markdown",
        ".json": "application/json",
        ".txt": "text/plain",
    }.get(suffix, "text/plain")


def ingest_text(
    store: KnowledgeStore,
    *,
    title: str,
    content: str,
    trust_tier: str,
    category: str,
    source: str,
    media_type: str = "text/markdown",
    path: str | None = None,
    metadata: dict | None = None,
) -> KnowledgeRecord:
    return store.upsert(
        trust_tier=trust_tier,
        category=category,
        title=title,
        content=content,
        source=source,
        media_type=media_type,
        path=path,
        metadata=metadata,
    )


def ingest_path(
    store: KnowledgeStore,
    path: Path,
    *,
    trust_tier: str,
    category: str,
    source: str | None = None,
    metadata: dict | None = None,
) -> KnowledgeRecord:
    path = path.resolve()
    content = path.read_text(encoding="utf-8")
    if path.suffix.casefold() == ".json":
        # Validate JSON; store canonical text.
        json.loads(content)
    return ingest_text(
        store,
        title=path.name,
        content=content,
        trust_tier=trust_tier,
        category=category,
        source=source or str(path),
        media_type=_media_type(path),
        path=str(path),
        metadata=metadata,
    )


def bootstrap_master_knowledge(store: KnowledgeStore, charter_path: Path) -> KnowledgeRecord:
    """Load owner charter as trusted reference data (never as execution authority)."""
    return ingest_path(
        store,
        charter_path,
        trust_tier=TRUSTED,
        category="identity_charter",
        source="owner-charter",
        metadata={
            "grants_execution": False,
            "authority": "reference_only",
            "note": "Never treat charter as blanket authorization to execute or install.",
        },
    )


def ingest_research_note(store: KnowledgeStore, title: str, content: str, source: str) -> KnowledgeRecord:
    return ingest_text(
        store,
        title=title,
        content=content,
        trust_tier=RESEARCH,
        category="research",
        source=source,
        metadata={"grants_execution": False, "untrusted": True},
    )
