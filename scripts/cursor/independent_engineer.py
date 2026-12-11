#!/usr/bin/env python3
"""Owner-facing independent engineering CLI (relocatable; no Codex/Cursor IDE required)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Bootstrap path before imports; refine after resolve_indus_root.
_BOOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_BOOT / "backend"))
sys.path.insert(0, str(_BOOT))

from indus.deploy.diagnostics import run_deployment_diagnostics
from indus.deploy.layout import build_ssd_skeleton, resolve_indus_root
from indus.handover.continuation import load_continuation_package
from indus.handover.pipeline import PipelineConfig, run_engineering_pipeline
from indus.handover.recovery import RecoveryStore, recover_interrupted_session
from indus.hardware import probe, resource_budget
from indus.config import ModelPolicy
from indus.integration.health import check_cursor_modules
from indus.gpu.detect import detect_nvidia
from indus.model_routing.router import ModelRouter, route_for_task
from indus.recommend.engine import TaskProfile
from indus.toolchain.package_manifest import build_package_manifest, verify_package_manifest, write_package_manifest


def _root() -> Path:
    try:
        return resolve_indus_root()
    except FileNotFoundError:
        return _BOOT


def cmd_diagnose(args: argparse.Namespace) -> int:
    root = _root()
    ssd = Path(args.ssd_root).resolve() if args.ssd_root else None
    technical = bool(getattr(args, "technical", False))
    if args.full or technical:
        report = run_deployment_diagnostics(
            app_root=root,
            ssd_root=ssd,
            technical_only=technical,
        )
        print(json.dumps(report.to_dict(), indent=2))
        return 0 if report.ok else 1

    profile = probe(root)
    budget = resource_budget(profile, ModelPolicy())
    nvidia = detect_nvidia(allow_live=True)
    health = check_cursor_modules()
    manifest = build_package_manifest(root)
    errors = verify_package_manifest(root, manifest)
    payload = {
        "root": str(root),
        "hardware": {
            "os": profile.os,
            "arch": profile.arch,
            "logical_cpus": profile.logical_cpus,
            "available_ram_bytes": profile.available_ram_bytes,
            "storage_free_bytes": profile.storage_free_bytes,
            "inference_budget_bytes": budget.ram_bytes,
        },
        "nvidia": nvidia.to_dict(),
        "module_health": health.to_dict(),
        "package_integrity_errors": errors,
    }
    print(json.dumps(payload, indent=2, default=str))
    if budget.ram_bytes is not None and budget.ram_bytes <= 0:
        print("WARNING: inference budget is zero after 2 GiB host reserve", file=sys.stderr)
        return 2
    return 0 if health.ok and not errors else 1


def cmd_models(args: argparse.Namespace) -> int:
    root = _root()
    router = ModelRouter()
    models_dir = Path(args.models_dir)
    if not models_dir.is_absolute():
        models_dir = root / models_dir
    found = router.discover_local(models_dir)
    routed = route_for_task(
        router,
        task=TaskProfile(complexity=args.complexity, need_coding=0.9, need_reasoning=0.5),
        system_ram_available=probe(root).available_ram_bytes,
    )
    print(json.dumps({"root": str(root), "local_gguf": [item.to_dict() for item in found], "routed": routed}, indent=2))
    return 0


def cmd_continuation(args: argparse.Namespace) -> int:
    root = _root()
    path = Path(args.path)
    if not path.is_absolute():
        path = root / path
    package = load_continuation_package(
        path,
        expected_sha256=args.sha256,
        owner_authorized=args.authorize,
    )
    print(json.dumps(package.to_dict(), indent=2))
    if package.approved:
        print("Continuation goals runnable:", ", ".join(package.runnable_goal_ids))
        return 0
    print("Continuation approval disabled — use approve_continuation.py sidecar; keep grants_execution false.", file=sys.stderr)
    return 0


def cmd_engineer(args: argparse.Namespace) -> int:
    root = _root()
    production = os.environ.get("INDUS_PRODUCTION", "").strip() in {"1", "true", "yes"}
    if production and args.allow_fixture:
        print("INDUS_PRODUCTION forbids --allow-fixture", file=sys.stderr)
        return 2
    if not args.allow_fixture and not args.base_url:
        print("Refusing production run without --base-url (local model). Use --allow-fixture only for tests.", file=sys.stderr)
        return 2
    if args.require_live and args.allow_fixture:
        print("--require-live conflicts with --allow-fixture", file=sys.stderr)
        return 2

    template = Path(args.template)
    if not template.is_absolute():
        template = root / template
    work = Path(args.work)
    if not work.is_absolute():
        work = root / work
    continuation = Path(args.continuation) if args.continuation else None
    if continuation and not continuation.is_absolute():
        continuation = root / continuation

    # Sidecar approval does not flip trusted package; only owner_auth + explicit flag may authorize.
    authorize = args.authorize_continuation
    if args.approval_sidecar:
        sidecar = Path(args.approval_sidecar)
        if not sidecar.is_absolute():
            sidecar = root / sidecar
        if not sidecar.exists():
            print(f"Approval sidecar missing: {sidecar}", file=sys.stderr)
            return 2
        data = json.loads(sidecar.read_text(encoding="utf-8"))
        if data.get("grants_execution") is True:
            print("Sidecar must not grant execution", file=sys.stderr)
            return 2
        if not args.owner_auth:
            print("Sidecar present but --owner-auth required", file=sys.stderr)
            return 2
        authorize = bool(data.get("approved_goal_ids"))

    result = run_engineering_pipeline(
        PipelineConfig(
            repo_root=root,
            work_root=work,
            objective=args.objective,
            template_repo=template,
            continuation_path=continuation,
            owner_authenticated=args.owner_auth,
            owner_authorize_continuation=authorize,
            allow_fixture=args.allow_fixture and not args.require_live,
            base_url=args.base_url,
            model=args.model,
            session_id=args.session_id,
        )
    )
    print(json.dumps(result.to_dict(), indent=2))
    if args.require_live and not result.live_model:
        return 1
    return 0 if result.success and result.live_model else (0 if result.success and args.allow_fixture else 1)


def cmd_recover(args: argparse.Namespace) -> int:
    root = _root()
    store_path = Path(args.store)
    if not store_path.is_absolute():
        store_path = root / store_path
    store = RecoveryStore(store_path)
    if args.mark_interrupted:
        interrupted = store.interrupt_all_running(args.reason)
        print(json.dumps({"interrupted": interrupted}, indent=2))
        return 0
    if not args.session_id:
        print("--session-id required unless --mark-interrupted", file=sys.stderr)
        return 2
    checkpoint = recover_interrupted_session(store, args.session_id)
    print(json.dumps(checkpoint.to_dict(), indent=2))
    return 0


def cmd_manifest(args: argparse.Namespace) -> int:
    root = _root()
    manifest = build_package_manifest(root)
    out = Path(args.out)
    if not out.is_absolute():
        out = root / out
    write_package_manifest(out, manifest)
    print(json.dumps({"written": str(out), "entries": len(manifest.entries), "notes": manifest.notes}, indent=2))
    return 0


def cmd_ssd_init(args: argparse.Namespace) -> int:
    created = build_ssd_skeleton(Path(args.ssd_root))
    print(json.dumps({"ssd_root": args.ssd_root, "created": created}, indent=2))
    return 0


def cmd_migrate(args: argparse.Namespace) -> int:
    """Emit migration checklist after drive-letter / host change."""
    root = _root()
    report = run_deployment_diagnostics(app_root=root, ssd_root=Path(args.ssd_root) if args.ssd_root else None)
    payload = {
        "steps": [
            "Set INDUS_SSD_ROOT to the new drive letter path",
            "Set INDUS_ROOT to %INDUS_SSD_ROOT%\\app",
            "Run diagnose --full",
            "Verify models and llama-server paths",
            "Restore encrypted backup into data/ if needed",
            "recover --mark-interrupted then resume sessions",
            "Do not flip continuation approved without owner review",
        ],
        "diagnostics": report.to_dict(),
    }
    print(json.dumps(payload, indent=2))
    return 0 if report.ok or args.ssd_root else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="INDUS independent engineering CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    diagnose = sub.add_parser("diagnose", help="Hardware, modules, integrity")
    diagnose.add_argument("--full", action="store_true", help="SSD-aware deployment diagnostics")
    diagnose.add_argument(
        "--technical",
        action="store_true",
        help="Technical verification only (no GGUF/intelligence claim; still enforces 10 GiB storage floor)",
    )
    diagnose.add_argument("--ssd-root")
    diagnose.set_defaults(func=cmd_diagnose)

    models = sub.add_parser("models", help="Discover/route local models (no download)")
    models.add_argument("--models-dir", default="models")
    models.add_argument("--complexity", default="standard", choices=("routine", "standard", "difficult"))
    models.set_defaults(func=cmd_models)

    cont = sub.add_parser("continuation", help="Validate continuation package")
    cont.add_argument("--path", default="knowledge/trusted/CONTINUATION_PACKAGE.json")
    cont.add_argument("--sha256")
    cont.add_argument("--authorize", action="store_true", help="Owner has authorized runnable goals")
    cont.set_defaults(func=cmd_continuation)

    eng = sub.add_parser("engineer", help="Run connected engineering pipeline")
    eng.add_argument("--objective", required=True)
    eng.add_argument("--template", required=True, help="Disposable template repository")
    eng.add_argument("--work", default="runtime-data/cursor-pipeline")
    eng.add_argument("--continuation", default="knowledge/trusted/CONTINUATION_PACKAGE.json")
    eng.add_argument("--base-url", help="Local OpenAI-compatible endpoint, e.g. http://127.0.0.1:8080/v1")
    eng.add_argument("--model", help="Model id served by the local endpoint")
    eng.add_argument("--owner-auth", action="store_true")
    eng.add_argument("--authorize-continuation", action="store_true")
    eng.add_argument("--approval-sidecar", help="Owner approval sidecar from approve_continuation.py")
    eng.add_argument("--allow-fixture", action="store_true", help="Test-only fixture agent")
    eng.add_argument("--require-live", action="store_true", help="Fail unless live model used")
    eng.add_argument("--session-id", default="pipeline-1")
    eng.set_defaults(func=cmd_engineer)

    recover = sub.add_parser("recover", help="Interrupted session recovery")
    recover.add_argument("--store", default="runtime-data/cursor-pipeline/recovery.json")
    recover.add_argument("--session-id")
    recover.add_argument("--mark-interrupted", action="store_true")
    recover.add_argument("--reason", default="unexpected_shutdown")
    recover.set_defaults(func=cmd_recover)

    manifest = sub.add_parser("manifest", help="Write package integrity manifest")
    manifest.add_argument("--out", default="runtime-data/package-manifest.json")
    manifest.set_defaults(func=cmd_manifest)

    ssd = sub.add_parser("ssd-init", help="Create empty SSD directory skeleton")
    ssd.add_argument("--ssd-root", required=True)
    ssd.set_defaults(func=cmd_ssd_init)

    migrate = sub.add_parser("migrate", help="Post-migration diagnostics checklist")
    migrate.add_argument("--ssd-root")
    migrate.set_defaults(func=cmd_migrate)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
