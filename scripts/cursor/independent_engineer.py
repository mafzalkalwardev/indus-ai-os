#!/usr/bin/env python3
"""Owner-facing independent engineering CLI (does not require Codex/Cursor IDE)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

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


def cmd_diagnose(args: argparse.Namespace) -> int:
    profile = probe(ROOT)
    budget = resource_budget(profile, ModelPolicy())
    nvidia = detect_nvidia(allow_live=True)
    health = check_cursor_modules()
    manifest = build_package_manifest(ROOT)
    errors = verify_package_manifest(ROOT, manifest)
    payload = {
        "hardware": {
            "os": profile.os,
            "arch": profile.arch,
            "logical_cpus": profile.logical_cpus,
            "available_ram_bytes": profile.available_ram_bytes,
            "storage_free_bytes": profile.storage_free_bytes,
            "inference_budget_bytes": budget.ram_bytes,
        },
        "nvidia": nvidia.to_dict() if hasattr(nvidia, "to_dict") else nvidia,
        "module_health": health.to_dict(),
        "package_integrity_errors": errors,
    }
    print(json.dumps(payload, indent=2, default=str))
    if budget.ram_bytes is not None and budget.ram_bytes <= 0:
        print("WARNING: inference budget is zero after 2 GiB host reserve", file=sys.stderr)
        return 2
    return 0 if health.ok and not errors else 1


def cmd_models(args: argparse.Namespace) -> int:
    router = ModelRouter()
    found = router.discover_local(Path(args.models_dir))
    routed = route_for_task(
        router,
        task=TaskProfile(complexity=args.complexity, need_coding=0.9, need_reasoning=0.5),
        system_ram_available=probe(ROOT).available_ram_bytes,
    )
    print(json.dumps({"local_gguf": [item.to_dict() for item in found], "routed": routed}, indent=2))
    return 0


def cmd_continuation(args: argparse.Namespace) -> int:
    package = load_continuation_package(
        Path(args.path),
        expected_sha256=args.sha256,
        owner_authorized=args.authorize,
    )
    print(json.dumps(package.to_dict(), indent=2))
    if package.approved:
        print("Continuation goals runnable:", ", ".join(package.runnable_goal_ids))
        return 0
    print("Continuation approval disabled — review package then re-run with --authorize after owner auth.", file=sys.stderr)
    return 0


def cmd_engineer(args: argparse.Namespace) -> int:
    if not args.allow_fixture and not args.base_url:
        print("Refusing production run without --base-url (local model). Use --allow-fixture only for tests.", file=sys.stderr)
        return 2
    result = run_engineering_pipeline(
        PipelineConfig(
            repo_root=ROOT,
            work_root=Path(args.work),
            objective=args.objective,
            template_repo=Path(args.template),
            continuation_path=Path(args.continuation) if args.continuation else None,
            owner_authenticated=args.owner_auth,
            owner_authorize_continuation=args.authorize_continuation,
            allow_fixture=args.allow_fixture,
            base_url=args.base_url,
            model=args.model,
            session_id=args.session_id,
        )
    )
    print(json.dumps(result.to_dict(), indent=2))
    return 0 if result.success and result.live_model else (0 if result.success and args.allow_fixture else 1)


def cmd_recover(args: argparse.Namespace) -> int:
    store = RecoveryStore(Path(args.store))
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
    manifest = build_package_manifest(ROOT)
    out = Path(args.out)
    write_package_manifest(out, manifest)
    print(json.dumps({"written": str(out), "entries": len(manifest.entries), "notes": manifest.notes}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="INDUS independent engineering CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    diagnose = sub.add_parser("diagnose", help="Hardware, modules, integrity")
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
    eng.add_argument("--allow-fixture", action="store_true", help="Test-only fixture agent")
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

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
