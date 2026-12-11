"""Deployment diagnostics for Host B / portable SSD."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
from typing import Any

from indus.config import ModelPolicy
from indus.deploy.layout import find_llama_server, find_portable_python, resolve_indus_root
from indus.gpu.detect import detect_nvidia
from indus.hardware import probe, resource_budget
from indus.integration.health import check_cursor_modules
from indus.toolchain.package_manifest import build_package_manifest, verify_package_manifest


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DiagnosticReport:
    root: str
    checks: list[Check] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks) and not self.blockers

    def to_dict(self) -> dict:
        return {
            "root": self.root,
            "ok": self.ok,
            "checks": [item.to_dict() for item in self.checks],
            "blockers": self.blockers,
            "warnings": self.warnings,
        }


def run_deployment_diagnostics(
    *,
    app_root: Path | None = None,
    ssd_root: Path | None = None,
    models_dir: Path | None = None,
    technical_only: bool = False,
) -> DiagnosticReport:
    """Run deployment diagnostics.

    ``technical_only=True`` verifies modules, integrity, reserves, and continuation
    gates without requiring GGUF models or inference budget. That mode is
    **technical verification only** — never claim conversational or coding intelligence.
    """
    root = app_root or resolve_indus_root()
    ssd = ssd_root or (Path(os.environ["INDUS_SSD_ROOT"]).resolve() if os.environ.get("INDUS_SSD_ROOT") else None)
    report = DiagnosticReport(root=str(root))
    report.checks.append(Check(
        "verification_mode",
        True,
        "technical_only" if technical_only else "full_including_intelligence_prereqs",
    ))

    profile = probe(root)
    budget = resource_budget(profile, ModelPolicy())
    report.checks.append(Check(
        "hardware_probe",
        profile.available_ram_bytes is not None,
        f"ram={profile.available_ram_bytes} free_storage={profile.storage_free_bytes} budget={budget.ram_bytes}",
    ))
    if budget.ram_bytes is not None and budget.ram_bytes <= 0:
        message = "Inference budget is zero after 2 GiB host reserve"
        if technical_only:
            report.warnings.append(message + " (expected on Host A; not a technical-path failure)")
        else:
            report.blockers.append(message)
    if profile.storage_free_bytes is not None and profile.storage_free_bytes < 10 * 1024**3:
        report.blockers.append("Less than 10 GiB free storage")

    # Lazy NVIDIA probe only when full diagnostics or SSD tooling check needs it.
    nvidia = detect_nvidia(allow_live=True)
    report.checks.append(Check("nvidia_detect", True, json.dumps(nvidia.to_dict())[:500]))
    if not nvidia.available:
        report.warnings.append("NVIDIA not detected — CPU llama.cpp fallback required for live inference")

    python = find_portable_python(ssd, root)
    report.checks.append(Check("portable_python", python is not None, str(python) if python else "missing"))
    if python is None:
        report.blockers.append("Portable Python missing (toolchains/python or .venv or INDUS_PYTHON)")

    server = find_llama_server(ssd, prefer_cuda=nvidia.available)
    report.checks.append(Check(
        "llama_server",
        server is not None or technical_only,
        str(server) if server else ("optional_missing" if technical_only else "missing on SSD toolchains"),
    ))
    if server is None:
        note = "llama-server binary not found under SSD toolchains"
        if technical_only:
            report.warnings.append(note + " (optional for technical-only verification)")
        else:
            report.warnings.append(note + " — start inference manually")

    health = check_cursor_modules()
    report.checks.append(Check("module_health", health.ok, f"blockers={len(health.blockers)}"))
    if not health.ok:
        report.blockers.extend(health.blockers)

    manifest = build_package_manifest(root)
    integrity = verify_package_manifest(root, manifest)
    report.checks.append(Check("app_integrity", not integrity, ",".join(integrity) or "ok"))

    models = models_dir or (ssd / "models" if ssd else root / "models")
    gguf = list(Path(models).rglob("*.gguf")) if Path(models).exists() else []
    report.checks.append(Check(
        "models_present",
        bool(gguf) or technical_only,
        f"count={len(gguf)} dir={models} technical_only={technical_only}",
    ))
    if not gguf:
        if technical_only:
            report.warnings.append(
                "No GGUF models — technical verification only; conversational/coding intelligence not claimed"
            )
        else:
            report.warnings.append("No GGUF models found — owner download required before live engineering")

    continuation = root / "knowledge" / "trusted" / "CONTINUATION_PACKAGE.json"
    if continuation.exists():
        data = json.loads(continuation.read_text(encoding="utf-8"))
        approved = bool(data.get("approved"))
        grants = bool(data.get("grants_execution"))
        report.checks.append(Check(
            "continuation_gates",
            grants is False,
            f"approved={approved} grants_execution={grants}",
        ))
        if grants:
            report.blockers.append("Continuation package illegally sets grants_execution=true")
        if approved:
            report.warnings.append("Continuation package approved=true — confirm owner intended this")
    else:
        report.checks.append(Check("continuation_gates", False, "missing package"))
        report.blockers.append("Continuation package missing")

    return report
