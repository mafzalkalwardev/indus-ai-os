"""Stable interface contracts for Cursor-developed modules."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ModuleContract:
    name: str
    package: str
    order: str
    public_api: tuple[str, ...]
    depends_on: tuple[str, ...]
    overlaps_codex: tuple[str, ...]
    integration_status: str  # isolated | advisory | wire_pending | blocked
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


CURSOR_MODULES: tuple[ModuleContract, ...] = (
    ModuleContract(
        "gpu",
        "indus.gpu",
        "C001",
        ("detect_nvidia", "plan_offload", "discover_cuda_llama"),
        (),
        ("indus.hardware", "indus.inference.managed"),
        "advisory",
        "Do not wire into ManagedEngine until Codex reviews.",
    ),
    ModuleContract(
        "recommend",
        "indus.recommend",
        "C001",
        ("recommend_models",),
        ("gpu",),
        ("indus.dashboard",),
        "advisory",
    ),
    ModuleContract(
        "benchmarks",
        "benchmarks",
        "C001",
        ("BenchmarkRunner", "write_reports"),
        (),
        (),
        "isolated",
    ),
    ModuleContract(
        "toolchain",
        "indus.toolchain",
        "C002",
        ("discover_toolchain", "default_manifest"),
        (),
        ("launchers.offline_runtime",),
        "advisory",
    ),
    ModuleContract(
        "repo_intel",
        "indus.repo_intel",
        "C002",
        ("build_index", "retrieve_relevant"),
        (),
        ("indus.knowledge",),
        "isolated",
        "Separate from knowledge FTS document index.",
    ),
    ModuleContract(
        "autodev",
        "indus.autodev",
        "C002",
        ("run_development_loop", "PermissionSet"),
        ("repo_intel",),
        ("indus.developer", "indus.goal_planner"),
        "isolated",
        "Filesystem loop complements SQLite developer workspaces.",
    ),
    ModuleContract(
        "permanent_knowledge",
        "indus.permanent_knowledge",
        "C003",
        ("KnowledgeStore", "ingest_path", "bootstrap_master_knowledge"),
        (),
        ("indus.knowledge",),
        "isolated",
    ),
    ModuleContract(
        "experience",
        "indus.experience",
        "C003",
        ("ExperienceStore",),
        ("permanent_knowledge",),
        (),
        "isolated",
    ),
    ModuleContract(
        "skills",
        "indus.skills",
        "C003",
        ("SkillRegistry",),
        (),
        (),
        "isolated",
    ),
    ModuleContract(
        "mesh",
        "indus.mesh",
        "C003",
        ("MeshMaster", "MeshScheduler"),
        (),
        (),
        "isolated",
    ),
    ModuleContract(
        "startup_intel",
        "indus.startup_intel",
        "C003",
        ("run_startup_intelligence",),
        ("permanent_knowledge", "experience", "toolchain", "gpu"),
        ("indus.lifecycle",),
        "advisory",
    ),
    ModuleContract(
        "worker",
        "worker.indus_worker",
        "C003",
        ("PortableWorker",),
        ("mesh",),
        (),
        "scaffolded",
    ),
)


INTEGRATION_SEQUENCE = (
    "Keep PR #20 (C001) → #21 (C002) → #22 (C003) → continuous mission.",
    "Merge only after Codex reviews ManagedEngine/dashboard wire-up.",
    "Prefer advisory APIs before mutating Codex-owned modules.",
    "Run tests/cursor combined suite after each Cursor PR lands.",
)
