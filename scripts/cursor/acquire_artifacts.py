#!/usr/bin/env python3
"""INDUS artifact acquisition — plan / verify / download with owner approval.

Never auto-downloads. Never invents checksums. Post-download digests are for
local integrity continuity only when upstream published no SHA-256.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = ROOT / "deploy" / "artifacts" / "ARTIFACT_MANIFEST.json"
DEFAULT_PROFILES = ROOT / "deploy" / "artifacts" / "ACQUISITION_PROFILES.json"

# Paths that look like Host A internal project SSD clones — EXTENDED forbidden.
HOST_A_INTERNAL_MARKERS = (
    Path(r"D:\INDUS\indus-cursor"),
    Path(r"C:\Users"),
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def artifacts_by_id(manifest: dict) -> dict[str, dict]:
    return {item["id"]: item for item in manifest["artifacts"]}


def resolve_profile_ids(profiles: dict, name: str) -> list[str]:
    profile = profiles["profiles"][name]
    ids = list(profile.get("artifact_ids") or [])
    if profile.get("extends"):
        base = resolve_profile_ids(profiles, profile["extends"])
        extra = list(profile.get("extra_artifact_ids") or [])
        # preserve order, unique
        seen: set[str] = set()
        merged: list[str] = []
        for item in base + extra:
            if item not in seen:
                seen.add(item)
                merged.append(item)
        return merged
    return ids


def free_bytes(path: Path) -> int | None:
    try:
        import shutil

        return shutil.disk_usage(path).free
    except OSError:
        return None


def is_host_a_internal(destination: Path) -> bool:
    resolved = destination.resolve()
    text = str(resolved).casefold()
    if "indus-cursor" in text and "\\appdata\\" not in text:
        # Allow only if under an explicit external SSD env marker
        if os.environ.get("INDUS_ALLOW_INTERNAL_ACQUIRE") == "1":
            return False
        return True
    if text.startswith("c:\\users"):
        return True
    return False


def cmd_plan(manifest: dict, profiles: dict, name: str) -> int:
    if name not in profiles["profiles"]:
        print(f"Unknown profile: {name}", file=sys.stderr)
        return 2
    profile = profiles["profiles"][name]
    ids = resolve_profile_ids(profiles, name)
    by_id = artifacts_by_id(manifest)
    rows = []
    missing_meta = []
    for artifact_id in ids:
        item = by_id.get(artifact_id)
        if item is None:
            missing_meta.append(artifact_id)
            continue
        rows.append({
            "id": artifact_id,
            "bytes": item.get("bytes") or item.get("bytes_estimate"),
            "sha256": item.get("sha256"),
            "download_url": item.get("download_url"),
            "status": item.get("status"),
            "checksum_authority": item.get("checksum_authority"),
        })
    payload = {
        "profile": name,
        "description": profile.get("description"),
        "destination_policy": profile.get("destination_policy"),
        "artifact_count": len(ids),
        "bytes_download_known": profile.get("bytes_download_known"),
        "wheelhouse_bytes_estimate": profile.get("wheelhouse_bytes_estimate"),
        "install_overhead_bytes": profile.get("install_overhead_bytes"),
        "bytes_storage_recommended": profile.get("bytes_storage_recommended"),
        "human_summary": profile.get("human_summary"),
        "excluded": profile.get("excluded"),
        "artifacts": rows,
        "missing_manifest_entries": missing_meta,
        "approval_required": True,
        "command_to_acquire": (
            f'python scripts/cursor/acquire_artifacts.py acquire --profile {name} '
            f'--ssd-root <EXTERNAL_SSD>\\INDUS --approve-profile --i-understand-storage'
        ),
    }
    print(json.dumps(payload, indent=2))
    return 1 if missing_meta else 0


def cmd_list_profiles(profiles: dict) -> int:
    out = {
        name: {
            "description": item.get("description"),
            "bytes_download_known": item.get("bytes_download_known"),
            "bytes_storage_recommended": item.get("bytes_storage_recommended"),
            "human_summary": item.get("human_summary"),
        }
        for name, item in profiles["profiles"].items()
    }
    print(json.dumps(out, indent=2))
    return 0


def download_resumable(url: str, dest: Path, *, expected_sha256: str | None, sha256_url: str | None) -> dict:
    if dest.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = Path(str(dest) + ".part")
    existing = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "INDUS-acquire/1.0"}
    if existing:
        headers["Range"] = f"bytes={existing}-"
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            mode = "ab" if existing and getattr(response, "status", 200) == 206 else "wb"
            if mode == "wb" and part.exists():
                part.unlink()
            with part.open(mode) as handle:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Download failed for {url}: {error}") from error
    part.replace(dest)
    digest = sha256_file(dest)
    result = {"path": str(dest), "sha256_computed": digest, "matched_expected": None}
    expected = expected_sha256
    if not expected and sha256_url:
        try:
            with urllib.request.urlopen(sha256_url, timeout=30) as response:
                text = response.read().decode("utf-8").strip().split()[0]
            if len(text) == 64 and all(c in "0123456789abcdefABCDEF" for c in text):
                expected = text
                result["sha256_from_companion"] = expected
        except Exception as error:  # noqa: BLE001
            result["companion_fetch_error"] = str(error)
    if expected:
        result["matched_expected"] = digest.casefold() == expected.casefold()
        if not result["matched_expected"]:
            dest.unlink(missing_ok=True)
            raise RuntimeError("Integrity verification failed against published checksum")
    else:
        result["note"] = (
            "No upstream SHA-256 available; computed digest recorded for local continuity only "
            "and is not independent authenticity proof."
        )
    return result


def cmd_acquire(
    manifest: dict,
    profiles: dict,
    *,
    name: str,
    ssd_root: Path,
    approve: bool,
    understand_storage: bool,
    dry_run: bool,
) -> int:
    if name not in profiles["profiles"]:
        print(f"Unknown profile: {name}", file=sys.stderr)
        return 2
    profile = profiles["profiles"][name]
    if name == "EXTENDED" and is_host_a_internal(ssd_root):
        print(
            "EXTENDED profile forbidden on Host A internal paths. "
            "Use an external SSD path or set INDUS_ALLOW_INTERNAL_ACQUIRE=1 only with owner intent.",
            file=sys.stderr,
        )
        return 2
    if profile.get("destination_policy") == "external_ssd_required" and is_host_a_internal(ssd_root):
        print(
            f"Profile {name} requires an external SSD destination (got {ssd_root}).",
            file=sys.stderr,
        )
        return 2
    if not approve:
        print("Refusing acquire without --approve-profile.", file=sys.stderr)
        return 2
    if not understand_storage:
        print("Refusing acquire without --i-understand-storage (confirm free space).", file=sys.stderr)
        return 2

    recommended = int(profile.get("bytes_storage_recommended") or 0)
    free = free_bytes(ssd_root if ssd_root.exists() else ssd_root.parent)
    if free is not None and recommended and free < recommended + 10 * 1024**3:
        print(
            json.dumps({
                "error": "insufficient_storage_admission",
                "free_bytes": free,
                "recommended_bytes": recommended,
                "also_require_10gib_reserve": True,
            }, indent=2),
            file=sys.stderr,
        )
        return 2

    ssd_root.mkdir(parents=True, exist_ok=True)
    ids = resolve_profile_ids(profiles, name)
    by_id = artifacts_by_id(manifest)
    results = []
    for artifact_id in ids:
        item = by_id[artifact_id]
        if item.get("included_in_repo") or item.get("status") in {"INCLUDED", "INCLUDED_UNAPPROVED", "LOCAL_BUILD_REQUIRED", "NOT_IN_PROFILE", "RESEARCH_ONLY"}:
            results.append({
                "id": artifact_id,
                "skipped": True,
                "reason": item.get("status") or "included_or_build",
                "build_command": item.get("build_command"),
            })
            continue
        url = item.get("download_url")
        if not url:
            results.append({"id": artifact_id, "skipped": True, "reason": "no_download_url"})
            continue
        rel = item.get("ssd_path")
        if not rel:
            results.append({"id": artifact_id, "error": "missing_ssd_path"})
            continue
        dest = ssd_root / rel
        if dry_run:
            results.append({"id": artifact_id, "dry_run": True, "dest": str(dest), "url": url, "bytes": item.get("bytes")})
            continue
        try:
            info = download_resumable(
                url,
                dest,
                expected_sha256=item.get("sha256"),
                sha256_url=item.get("sha256_url"),
            )
            results.append({"id": artifact_id, "ok": True, **info})
        except FileExistsError as error:
            results.append({"id": artifact_id, "ok": False, "error": str(error)})
        except Exception as error:  # noqa: BLE001
            results.append({"id": artifact_id, "ok": False, "error": str(error)})

    ok = all(item.get("ok", True) for item in results if not item.get("skipped") and not item.get("dry_run"))
    print(json.dumps({"profile": name, "ssd_root": str(ssd_root), "ok": ok, "results": results}, indent=2))
    return 0 if ok else 1


def cmd_verify(manifest: dict, profiles: dict, ssd_root: Path, profile: str | None) -> int:
    ids = resolve_profile_ids(profiles, profile) if profile else [
        item["id"] for item in manifest["artifacts"]
        if item.get("download_url") or item.get("ssd_path", "").endswith((".zip", ".gguf", ".7z", ".exe"))
    ]
    by_id = artifacts_by_id(manifest)
    results = []
    ok = True
    for artifact_id in ids:
        item = by_id.get(artifact_id)
        if item is None:
            results.append({"id": artifact_id, "ok": False, "detail": "unknown_id"})
            ok = False
            continue
        if item.get("status") in {"LOCAL_BUILD_REQUIRED", "INCLUDED", "INCLUDED_UNAPPROVED", "NOT_IN_PROFILE", "RESEARCH_ONLY"}:
            path = ssd_root / item["ssd_path"] if item.get("ssd_path") else None
            present = path.exists() if path else False
            results.append({"id": artifact_id, "ok": True, "detail": "non_download", "present": present})
            continue
        rel = item.get("ssd_path")
        path = ssd_root / rel
        if not path.is_file():
            results.append({"id": artifact_id, "ok": False, "detail": "missing", "path": str(path)})
            ok = False
            continue
        expected = item.get("sha256")
        actual = sha256_file(path)
        if expected:
            match = actual.casefold() == expected.casefold()
            results.append({"id": artifact_id, "ok": match, "detail": "checksum_ok" if match else "checksum_mismatch"})
            ok = ok and match
        else:
            results.append({
                "id": artifact_id,
                "ok": True,
                "detail": "present_no_upstream_sha256",
                "sha256_computed_local_only": actual,
            })
    print(json.dumps({"ok": ok, "ssd_root": str(ssd_root), "results": results}, indent=2))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="INDUS artifact acquisition (owner-approved)")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--profiles", type=Path, default=DEFAULT_PROFILES)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("profiles")

    plan = sub.add_parser("plan", help="Show exact sizes and URLs for a profile (no download)")
    plan.add_argument("--profile", required=True, choices=("MINIMAL", "HOST_B", "EXTENDED", "COMPUTE_MESH"))

    acquire = sub.add_parser("acquire", help="Download a profile to external SSD after approval")
    acquire.add_argument("--profile", required=True, choices=("MINIMAL", "HOST_B", "EXTENDED", "COMPUTE_MESH"))
    acquire.add_argument("--ssd-root", type=Path, required=True)
    acquire.add_argument("--approve-profile", action="store_true")
    acquire.add_argument("--i-understand-storage", action="store_true")
    acquire.add_argument("--dry-run", action="store_true")

    verify = sub.add_parser("verify")
    verify.add_argument("--ssd-root", type=Path, required=True)
    verify.add_argument("--profile", choices=("MINIMAL", "HOST_B", "EXTENDED", "COMPUTE_MESH"))

    # Back-compat single-artifact download
    download = sub.add_parser("download")
    download.add_argument("--ssd-root", type=Path, required=True)
    download.add_argument("--artifact-id", required=True)
    download.add_argument("--approve-download", action="store_true")

    args = parser.parse_args(argv)
    manifest = load_json(args.manifest)
    profiles = load_json(args.profiles)

    if args.command == "profiles":
        return cmd_list_profiles(profiles)
    if args.command == "plan":
        return cmd_plan(manifest, profiles, args.profile)
    if args.command == "acquire":
        return cmd_acquire(
            manifest,
            profiles,
            name=args.profile,
            ssd_root=args.ssd_root,
            approve=args.approve_profile,
            understand_storage=args.i_understand_storage,
            dry_run=args.dry_run,
        )
    if args.command == "verify":
        return cmd_verify(manifest, profiles, args.ssd_root, args.profile)
    if args.command == "download":
        if not args.approve_download:
            print("Refusing download without --approve-download.", file=sys.stderr)
            return 2
        item = artifacts_by_id(manifest).get(args.artifact_id)
        if not item or not item.get("download_url"):
            print("Unknown artifact or no URL", file=sys.stderr)
            return 2
        dest = args.ssd_root / item["ssd_path"]
        try:
            info = download_resumable(
                item["download_url"],
                dest,
                expected_sha256=item.get("sha256"),
                sha256_url=item.get("sha256_url"),
            )
        except Exception as error:  # noqa: BLE001
            print(str(error), file=sys.stderr)
            return 1
        print(json.dumps({"id": args.artifact_id, **info}, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
