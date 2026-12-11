"""Permanent knowledge and startup intelligence fixtures."""

from pathlib import Path

from indus.permanent_knowledge.ingest import bootstrap_master_knowledge, ingest_path, ingest_research_note
from indus.permanent_knowledge.store import KnowledgeStore
from indus.startup_intel.workflow import ApprovedGoal, StartupPolicy, run_startup_intelligence
from indus.experience.store import ExperienceStore


def test_ingest_retrieve_and_survive_restart(tmp_path: Path):
    db = tmp_path / "k.sqlite3"
    store = KnowledgeStore(db)
    charter = Path("knowledge/trusted/INDUS_MASTER_KNOWLEDGE.md")
    record = bootstrap_master_knowledge(store, charter)
    assert record.trust_tier == "trusted"
    assert record.metadata.get("grants_execution") is False
    ingest_research_note(store, "rpc-note", "llama.cpp RPC research", "fixture")
    ingest_path(
        store,
        Path("knowledge/hardware/host_profiles.json"),
        trust_tier="hardware",
        category="hardware_inventory",
    )
    hits = store.retrieve("Compute Mesh RTX 4060 portable SSD")
    assert hits and hits[0][1].trust_tier in {"trusted", "hardware"}
    # Duplicate detection
    again = bootstrap_master_knowledge(store, charter)
    assert again.content_sha256 == record.content_sha256
    # Restart
    store2 = KnowledgeStore(db)
    assert len(store2.list_active()) >= 2


def test_startup_recovers_approved_goals_only(tmp_path: Path):
    knowledge = KnowledgeStore(tmp_path / "k.sqlite3")
    bootstrap_master_knowledge(knowledge, Path("knowledge/trusted/INDUS_MASTER_KNOWLEDGE.md"))
    experience = ExperienceStore(tmp_path / "e.sqlite3")
    goals = [
        ApprovedGoal("ok", "Approved work", True),
        ApprovedGoal("no", "Not approved", False),
    ]
    report = run_startup_intelligence(
        home=Path.cwd(),
        knowledge=knowledge,
        experience=experience,
        goals=goals,
        policy=StartupPolicy(autonomous_operation=False, require_owner_auth=True),
        owner_authenticated=True,
    )
    assert "ok" in report.runnable_goals
    assert "no" not in report.runnable_goals
    assert any("USB/SSD" in note for note in report.notes)
