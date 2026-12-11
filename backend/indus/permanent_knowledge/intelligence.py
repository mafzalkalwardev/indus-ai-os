"""C008 extensions: contradiction hints, research-to-knowledge workflow."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re

from indus.permanent_knowledge.ingest import ingest_research_note
from indus.permanent_knowledge.store import KnowledgeStore, KnowledgeRecord
from indus.permanent_knowledge.trust import RESEARCH, TRUSTED


@dataclass
class Contradiction:
    left_id: str
    right_id: str
    overlap_terms: list[str]
    note: str

    def to_dict(self) -> dict:
        return asdict(self)


NEGATION = re.compile(r"\b(not|never|no|cannot|don't|do not)\b", re.I)


def detect_contradictions(store: KnowledgeStore, *, limit: int = 20) -> list[Contradiction]:
    records = store.list_active()
    found: list[Contradiction] = []
    for index, left in enumerate(records):
        left_tokens = set(re.findall(r"[A-Za-z]{4,}", left.content[:4000].casefold()))
        left_neg = bool(NEGATION.search(left.content[:2000]))
        for right in records[index + 1 :]:
            if left.trust_tier == right.trust_tier == TRUSTED:
                continue
            right_tokens = set(re.findall(r"[A-Za-z]{4,}", right.content[:4000].casefold()))
            overlap = sorted(left_tokens & right_tokens)
            if len(overlap) < 6:
                continue
            right_neg = bool(NEGATION.search(right.content[:2000]))
            if left_neg != right_neg:
                found.append(
                    Contradiction(
                        left.id,
                        right.id,
                        overlap[:12],
                        "Possible negation conflict — human review required; not auto-executable",
                    )
                )
            if len(found) >= limit:
                return found
    return found


def research_to_knowledge(
    store: KnowledgeStore,
    *,
    topic: str,
    summary: str,
    sources: list[str],
) -> KnowledgeRecord:
    """Stage research as untrusted knowledge. Never becomes execution authority."""
    body = (
        f"# Research summary: {topic}\n\n{summary}\n\n## Sources\n"
        + "\n".join(f"- {source}" for source in sources)
        + "\n\n## Authority\nUnverified research. Requires owner promotion to trusted tier.\n"
    )
    return ingest_research_note(store, f"research:{topic}", body, source="research-workflow")


def promote_to_trusted(store: KnowledgeStore, record_id: str, *, owner_approved: bool) -> KnowledgeRecord:
    if not owner_approved:
        raise PermissionError("Owner approval required to promote research to trusted")
    record = store.get(record_id)
    if record.trust_tier != RESEARCH:
        raise ValueError("Only research records can be promoted")
    # Content must change so upsert does not short-circuit on identical SHA-256.
    promoted_body = (
        f"{record.content.rstrip()}\n\n"
        f"---\nPromoted to trusted reference by owner approval.\n"
        f"Source research id: {record.id}\n"
        f"Still does not grant execution authority.\n"
    )
    promoted = store.upsert(
        trust_tier=TRUSTED,
        category="promoted_research",
        title=f"Trusted: {record.title}",
        content=promoted_body,
        source=f"promoted:{record.id}",
        metadata={"grants_execution": False, "promoted_from": record.id},
    )
    store.invalidate(record_id, "superseded_by_owner_promotion")
    return promoted

