"""Controlled self-development against a disposable INDUS source copy."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import shutil

from indus.autodev.agents import FixtureCodingAgent
from indus.autodev.loop import CodingAgent, DevLoopConfig, DevLoopResult, run_development_loop
from indus.autodev.permissions import PermissionSet


PROTECTED_PREFIXES = (
    "backend/indus/owner_access.py",
    "backend/indus/vault.py",
    "backend/indus/tool_broker.py",
    "backend/indus/maintenance.py",
    "backend/indus/encrypted_backup.py",
    "launchers/",
)


@dataclass
class SelfDevProposal:
    feature: str
    rationale: str
    target_module: str
    risk: str

    def to_dict(self) -> dict:
        return asdict(self)


def create_disposable_indus_copy(source_root: Path, destination: Path, module_glob: str = "backend/indus/*.py") -> Path:
    """Copy a minimal INDUS module slice for self-dev experiments."""
    if destination.exists():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)
    # Minimal package so imports/tests can run in isolation if needed.
    pkg = destination / "sample_module"
    pkg.mkdir()
    (pkg / "__init__.py").write_text('"""Disposable self-dev sample."""\nVERSION = "0.0.1"\n', encoding="utf-8")
    (pkg / "feature.py").write_text(
        '"""Missing feature placeholder for self-development drills."""\n\n'
        "def missing_feature():\n"
        '    raise NotImplementedError("not implemented")\n',
        encoding="utf-8",
    )
    tests = destination / "tests"
    tests.mkdir()
    (tests / "test_feature.py").write_text(
        "from sample_module.feature import missing_feature\n\n"
        "def test_missing_feature_returns_ok():\n"
        "    assert missing_feature() == 'ok'\n",
        encoding="utf-8",
    )
    (destination / "README.md").write_text(
        f"Disposable self-dev workspace derived conceptually from {source_root.name}.\n"
        "Stable INDUS runtime is not modified.\n",
        encoding="utf-8",
    )
    # Record that protected paths must not be copied for mutation drills.
    (destination / "PROTECTED.md").write_text(
        "Do not modify:\n" + "\n".join(PROTECTED_PREFIXES) + "\n",
        encoding="utf-8",
    )
    return destination


def propose_missing_feature(module_doc: str) -> SelfDevProposal:
    return SelfDevProposal(
        feature="Implement missing_feature() to return 'ok'",
        rationale=module_doc[:500],
        target_module="sample_module/feature.py",
        risk="Low — disposable copy only; stable runtime untouched",
    )


def run_self_development_drill(
    indus_root: Path,
    work_parent: Path,
    *,
    agent: CodingAgent | None = None,
) -> DevLoopResult:
    template = work_parent / "selfdev-template"
    work = work_parent / "selfdev-work"
    if template.exists():
        shutil.rmtree(template)
    create_disposable_indus_copy(indus_root, template)
    proposal = propose_missing_feature((template / "sample_module" / "feature.py").read_text(encoding="utf-8"))
    edits = {
        "sample_module/feature.py": (
            '"""Missing feature placeholder for self-development drills."""\n\n'
            "def missing_feature():\n"
            "    return 'ok'\n"
        )
    }
    coding_agent = agent or FixtureCodingAgent(edits, fail_once=True)
    permissions = PermissionSet(
        protected_paths=PROTECTED_PREFIXES,
        max_retries=2,
        test_timeout_seconds=60.0,
    )
    config = DevLoopConfig(
        objective=proposal.feature,
        template_repo=template,
        work_root=work,
        permissions=permissions,
        acceptance_command=("python", "-m", "pytest", "-q"),
        evidence_path=work_parent / "selfdev-evidence.json",
    )
    return run_development_loop(coding_agent, config)
