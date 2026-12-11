"""Modular startup workflow: detect → verify → load knowledge → resume approved goals."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from indus.hardware import probe, resource_budget
from indus.config import ModelPolicy
from indus.permanent_knowledge.store import KnowledgeStore
from indus.permanent_knowledge.trust import TRUSTED, GOAL_INFLUENCE
from indus.toolchain.discover import discover_toolchain
from indus.gpu.detect import detect_nvidia
from indus.experience.store import ExperienceStore


@dataclass
class StartupPolicy:
    autonomous_operation: bool = False  # owner-controlled; default off
    allow_unapproved_goals: bool = False
    require_owner_auth: bool = True
    min_free_storage_bytes: int = 10 * 1024**3
    host_reserve_gib: int = 2


@dataclass
class ApprovedGoal:
    goal_id: str
    title: str
    approved: bool
    resource_hint_ram: int = 0
    status: str = "pending"  # pending|runnable|blocked|paused


@dataclass
class StartupReport:
    started_at: str
    finished_at: str
    hardware: dict[str, Any]
    nvidia: dict[str, Any]
    toolchain_missing_required: list[str]
    knowledge_loaded: list[str]
    experiences_available: int
    goals_considered: list[dict[str, Any]]
    runnable_goals: list[str]
    blocked_reasons: list[str]
    resumed: list[str]
    policy: dict[str, Any]
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def run_startup_intelligence(
    *,
    home: Path,
    knowledge: KnowledgeStore,
    experience: ExperienceStore,
    goals: list[ApprovedGoal],
    policy: StartupPolicy | None = None,
    owner_authenticated: bool = False,
) -> StartupReport:
    policy = policy or StartupPolicy()
    started = datetime.now(UTC).isoformat()
    notes: list[str] = []
    blocked: list[str] = []

    # 1–2 hardware + GPU
    profile = probe(home)
    budget = resource_budget(profile, ModelPolicy(minimum_host_reserve_gib=policy.host_reserve_gib))
    nvidia = detect_nvidia(allow_live=True)
    hardware = {
        "os": profile.os,
        "arch": profile.arch,
        "logical_cpus": profile.logical_cpus,
        "available_ram_bytes": profile.available_ram_bytes,
        "storage_free_bytes": profile.storage_free_bytes,
        "inference_budget_bytes": budget.ram_bytes,
    }

    # 3 toolchain
    toolchain = discover_toolchain(home, run_health=False, allow_live=True)

    # 4–6 knowledge + identity
    trusted = knowledge.list_active(TRUSTED)
    relevant = knowledge.retrieve(
        "architecture objectives hardware mission startup",
        limit=5,
        trust_tiers=GOAL_INFLUENCE,
    )
    knowledge_loaded = [item.title for _, item in relevant] + [item.title for item in trusted[:3]]

    # experiences
    experiences_available = len(experience.retrieve("development engineering", verified_only=True, limit=50))

    if policy.require_owner_auth and not owner_authenticated:
        blocked.append("Owner authentication required before autonomous resume")
        notes.append("Startup continues in observation mode only")

    if profile.storage_free_bytes is not None and profile.storage_free_bytes < policy.min_free_storage_bytes:
        blocked.append("Insufficient free storage (<10 GiB policy)")

    # 7–9 goals
    considered = []
    runnable: list[str] = []
    resumed: list[str] = []
    for goal in goals:
        entry = {"goal_id": goal.goal_id, "title": goal.title, "approved": goal.approved, "status": goal.status}
        if not goal.approved:
            entry["status"] = "blocked"
            entry["reason"] = "unapproved"
            if policy.allow_unapproved_goals:
                notes.append(f"Policy forbids unapproved goals; ignored {goal.goal_id}")
            considered.append(entry)
            continue
        if policy.require_owner_auth and not owner_authenticated:
            entry["status"] = "paused"
            entry["reason"] = "auth_required"
            considered.append(entry)
            continue
        if goal.resource_hint_ram and budget.ram_bytes is not None and goal.resource_hint_ram > budget.ram_bytes:
            entry["status"] = "blocked"
            entry["reason"] = "insufficient_ram_budget"
            considered.append(entry)
            continue
        if not policy.autonomous_operation:
            entry["status"] = "runnable"
            entry["reason"] = "awaiting_explicit_start"
            runnable.append(goal.goal_id)
            considered.append(entry)
            continue
        # Autonomous only when explicitly enabled + approved + resources OK.
        entry["status"] = "resumed"
        runnable.append(goal.goal_id)
        resumed.append(goal.goal_id)
        considered.append(entry)

    notes.append("USB/SSD attachment alone does not start INDUS; owner-initiated launch required.")
    finished = datetime.now(UTC).isoformat()
    return StartupReport(
        started_at=started,
        finished_at=finished,
        hardware=hardware,
        nvidia=nvidia.to_dict(),
        toolchain_missing_required=toolchain.missing_required,
        knowledge_loaded=knowledge_loaded,
        experiences_available=experiences_available,
        goals_considered=considered,
        runnable_goals=runnable,
        blocked_reasons=blocked,
        resumed=resumed,
        policy=asdict(policy),
        notes=notes,
    )
