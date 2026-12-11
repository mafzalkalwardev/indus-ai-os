"""Permanent, model-independent knowledge store for INDUS."""

from indus.permanent_knowledge.store import KnowledgeStore, KnowledgeRecord
from indus.permanent_knowledge.ingest import ingest_path, ingest_text

__all__ = ["KnowledgeStore", "KnowledgeRecord", "ingest_path", "ingest_text"]
