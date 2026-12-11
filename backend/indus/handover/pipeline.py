"""End-to-end independent engineering pipeline (production path).

Fixture agents are rejected unless allow_fixture=True (tests only).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
import shutil
import sys
from typing import Any

from indus.autodev.agents import FixtureCodingAgent, OpenAICompatibleCodingAgent
from indus.autodev.loop import CodingAgent, DevLoopConfig, run_development_loop
from indus.autodev.permissions import PermissionSet
from indus.autodev.session import SessionStore
from indus.config import ModelPolicy
from indus.deploy.guards import ProductionGuardError, assert_live_agent, production_fixture_forbidden
from indus.experience.store import ExperienceStore
from indus.handover.continuation import ContinuationPackage, load_continuation_package
from indus.handover.recovery import RecoveryStore
from indus.hardware import probe, resource_budget
from indus.integration.health import check_cursor_modules
from indus.model_routing.router import ModelRouter, route_for_task
from indus.permanent_knowledge.ingest import bootstrap_master_knowledge
from indus.permanent_knowledge.store import KnowledgeStore
from indus.recommend.engine import TaskProfile
from indus.startup_intel.workflow import ApprovedGoal, StartupPolicy, run_startup_intelligence
from indus.toolchain.discover import discover_toolchain
from indus.toolchain.package_manifest import build_package_manifest, verify_package_manifest



@dataclass
class PipelineConfig:
    repo_root: Path
    work_root: Path
    objective: str
    template_repo: Path
    continuation_path: Path | None = None
    owner_authenticated: bool = False
    owner_authorize_continuation: bool = False
    allow_fixture: bool = False
    base_url: str | None = None
    model: str | None = None
    acceptance_command: tuple[str, ...] = (sys.executable, "-m", "pytest", "-q", "tests")
    session_id: str = "pipeline-1"


@dataclass
class PipelineResult:
    success: bool
    live_model: bool
    phases: list[dict[str, Any]] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    commit: str | None = None
    model_selected: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class EngineeringPipeline:
    """Connects Mission modules into one owner-invoked execution path."""

    def __init__(self, config: PipelineConfig):
        self.config = config
        self.work = Path(config.work_root)
        self.work.mkdir(parents=True, exist_ok=True)
        self.knowledge = KnowledgeStore(self.work / "knowledge.sqlite3")
        self.experience = ExperienceStore(self.work / "experience.sqlite3")
        self.sessions = SessionStore(self.work / "sessions.json")
        self.recovery = RecoveryStore(self.work / "recovery.json")
        self.phases: list[dict[str, Any]] = []

    def _phase(self, name: str, ok: bool, **detail: Any) -> None:
        self.phases.append({"name": name, "ok": ok, **detail})

    def run(self) -> PipelineResult:
        blockers: list[str] = []
        notes: list[str] = []
        cfg = self.config
        self.recovery.mark(cfg.session_id, cfg.objective, "start")

        # Module connectivity
        health = check_cursor_modules()
        self._phase("module_health", health.ok, blockers=health.blockers)
        if not health.ok:
            blockers.extend(health.blockers)

        # Hardware + budget
        profile = probe(cfg.repo_root)
        budget = resource_budget(profile, ModelPolicy())
        self._phase(
            "hardware_detection",
            profile.available_ram_bytes is not None,
            available_ram=profile.available_ram_bytes,
            inference_budget=budget.ram_bytes,
        )
        if budget.ram_bytes is not None and budget.ram_bytes <= 0:
            blockers.append("Inference budget is zero after 2 GiB host reserve")

        # Toolchain + package integrity
        toolchain = discover_toolchain(cfg.repo_root, run_health=False)
        manifest = build_package_manifest(cfg.repo_root)
        integrity = verify_package_manifest(cfg.repo_root, manifest)
        self._phase("toolchain_and_integrity", not integrity, missing=toolchain.missing_required, integrity_errors=integrity)

        # Knowledge + continuation
        charter = cfg.repo_root / "knowledge/trusted/INDUS_MASTER_KNOWLEDGE.md"
        if charter.exists():
            bootstrap_master_knowledge(self.knowledge, charter)
        continuation: ContinuationPackage | None = None
        if cfg.continuation_path:
            continuation = load_continuation_package(
                cfg.continuation_path,
                owner_authorized=cfg.owner_authorize_continuation and cfg.owner_authenticated,
            )
            notes.extend(continuation.notes)
            self.knowledge.upsert(
                trust_tier="trusted",
                category="continuation",
                title=continuation.data.get("package_id", "continuation"),
                content=json_dump(continuation.data),
                source=str(continuation.path),
                metadata={
                    "grants_execution": False,
                    "sha256": continuation.sha256,
                    "approved": continuation.approved,
                },
            )
        self._phase(
            "continuation_loaded",
            continuation is not None,
            approved=bool(continuation and continuation.approved),
            runnable=continuation.runnable_goal_ids if continuation else [],
        )

        goals = [ApprovedGoal("pipeline", cfg.objective, approved=cfg.owner_authenticated)]
        if continuation and continuation.approved:
            for goal_id in continuation.runnable_goal_ids:
                goals.append(ApprovedGoal(goal_id, goal_id, approved=True))
        startup = run_startup_intelligence(
            home=cfg.repo_root,
            knowledge=self.knowledge,
            experience=self.experience,
            goals=goals,
            policy=StartupPolicy(require_owner_auth=True, autonomous_operation=False),
            owner_authenticated=cfg.owner_authenticated,
        )
        self._phase("startup_intelligence", "pipeline" in startup.runnable_goals or not cfg.owner_authenticated, report=startup.to_dict())

        # Model selection (catalog/router — does not download)
        router = ModelRouter()
        router.discover_local(cfg.repo_root / "models")
        routed = route_for_task(
            router,
            task=TaskProfile(complexity="standard", need_coding=0.9, need_reasoning=0.6),
            system_ram_available=profile.available_ram_bytes,
        )
        selected = cfg.model or (routed[0]["model_id"] if routed else None)
        self._phase("model_selection", bool(selected), selected=selected, candidates=len(routed))

        # Agent selection — production rejects fixtures
        agent: CodingAgent
        live = False
        if cfg.base_url and selected:
            agent = OpenAICompatibleCodingAgent(cfg.base_url, selected)
            live = True
            try:
                assert_live_agent(agent)
                production_fixture_forbidden(allow_fixture=False, agent=agent)
            except ProductionGuardError as error:
                blockers.append(str(error))
                self.recovery.complete(cfg.session_id, success=False)
                return PipelineResult(False, True, self.phases, blockers, model_selected=selected, notes=notes)
        elif cfg.allow_fixture:
            agent = FixtureCodingAgent({"README.md": "# fixture\n"})
            notes.append("Fixture agent allowed for tests only — not production acceptance")
        else:
            blockers.append("No live local model endpoint configured (require --base-url and model)")
            self.recovery.complete(cfg.session_id, success=False)
            return PipelineResult(False, False, self.phases, blockers, notes=notes)


        if blockers and live:
            # Live path still blocked by resource policy.
            self._phase("resource_admission", False, blockers=blockers)
            self.recovery.complete(cfg.session_id, success=False)
            return PipelineResult(False, True, self.phases, blockers, model_selected=selected, notes=notes)

        if not cfg.template_repo.exists():
            blockers.append(f"Template repo missing: {cfg.template_repo}")
            self.recovery.complete(cfg.session_id, success=False)
            return PipelineResult(False, live, self.phases, blockers, model_selected=selected, notes=notes)

        workspace = self.work / "dev-workspace"
        if workspace.exists():
            shutil.rmtree(workspace)
        self.sessions.create(cfg.session_id, cfg.objective)
        self.recovery.mark(cfg.session_id, cfg.objective, "autodev", workspace=str(workspace))

        result = run_development_loop(
            agent,
            DevLoopConfig(
                objective=cfg.objective,
                template_repo=cfg.template_repo,
                work_root=workspace,
                permissions=PermissionSet(max_retries=3),
                acceptance_command=cfg.acceptance_command,
                evidence_path=self.work / "evidence.json",
            ),
        )
        self.sessions.complete(cfg.session_id, success=result.success, workspace=result.workspace, commit=result.commit)
        self.recovery.complete(cfg.session_id, success=result.success)
        self._phase("autodev_loop", result.success, live=result.live_model, commit=result.commit, retries=result.retries)

        if result.success:
            self.experience.record(
                objective=cfg.objective,
                strategy="engineering-pipeline",
                successful_solution=f"commit={result.commit}",
                verification_evidence={"live": result.live_model, "commit": result.commit},
                completion_status="succeeded",
                lessons=["pipeline connected goal→model→tests→git"],
                provenance="live-verified" if result.live_model else "fixture-verified",
                verified=True,
                confidence=0.8 if result.live_model else 0.5,
                model_used=selected,
            )
        self._phase("experience_recorded", result.success)

        return PipelineResult(
            success=result.success and not blockers,
            live_model=result.live_model,
            phases=self.phases,
            blockers=blockers,
            commit=result.commit,
            model_selected=selected,
            notes=notes + result.notes,
        )


def json_dump(data: dict[str, Any]) -> str:
    import json

    return json.dumps(data, indent=2, ensure_ascii=True)


def run_engineering_pipeline(config: PipelineConfig) -> PipelineResult:
    return EngineeringPipeline(config).run()
