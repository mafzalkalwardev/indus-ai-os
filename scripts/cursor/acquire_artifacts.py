#!/usr/bin/env python3
"""Resumable artifact acquisition with integrity verification.

Does NOT download unless --approve-download is passed for each artifact id.
Default mode: list / verify / plan only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = ROOT / "deploy" / "artifacts" / "ARTIFACT_MANIFEST.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def cmd_list(manifest: dict) -> int:
    rows = []
    for item in manifest["artifacts"]:
        rows.append({
            "id": item["id"],
            "status": item.get("status"),
            "required": item.get("required"),
            "included_in_repo": item.get("included_in_repo"),
            "approx_bytes": item.get("approx_bytes"),
            "sha256": item.get("sha256"),
            "official_source": item.get("official_source"),
        })
    print(json.dumps({"policy": manifest.get("policy"), "artifacts": rows}, indent=2))
    return 0


def cmd_verify(manifest: dict, ssd_root: Path) -> int:
    results = []
    ok = True
    for item in manifest["artifacts"]:
        rel = item.get("ssd_path")
        entry = {"id": item["id"], "ok": True, "detail": ""}
        if item.get("included_in_repo") and not rel:
            results.append(entry)
            continue
        if not rel or rel.endswith("/"):
            path = ssd_root / rel if rel else None
            if path and path.is_dir() and any(path.iterdir()):
                entry["detail"] = "directory_nonempty"
            elif item.get("required") and item.get("status", "").startswith("REQUIRED"):
                entry["ok"] = False
                entry["detail"] = "missing_or_empty"
                ok = False
            else:
                entry["detail"] = "absent_optional_or_dir"
            results.append(entry)
            continue
        target = ssd_root / rel
        if not target.is_file():
            if item.get("required"):
                entry["ok"] = False
                entry["detail"] = "file_missing"
                ok = False
            else:
                entry["detail"] = "file_absent_optional"
            results.append(entry)
            continue
        expected = item.get("sha256")
        if expected:
            actual = sha256_file(target)
            if actual.casefold() != str(expected).casefold():
                entry["ok"] = False
                entry["detail"] = "checksum_mismatch"
                ok = False
            else:
                entry["detail"] = "checksum_ok"
        else:
            entry["detail"] = "present_no_checksum_recorded"
            entry["computed_sha256"] = sha256_file(target)
        results.append(entry)
    print(json.dumps({"ok": ok, "results": results}, indent=2))
    return 0 if ok else 1


def download_resumable(url: str, dest: Path, *, expected_sha256: str | None) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    existing = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={existing}-"} if existing else {}
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            mode = "ab" if existing and response.status == 206 else "wb"
            if mode == "wb" and part.exists():
                part.unlink()
            with part.open(mode) as handle:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Download failed: {error}") from error
    part.replace(dest)
    digest = sha256_file(dest)
    if expected_sha256 and digest.casefold() != expected_sha256.casefold():
        dest.unlink(missing_ok=True)
        raise RuntimeError("Downloaded artifact failed integrity verification")
    return digest


def cmd_download(manifest: dict, ssd_root: Path, artifact_id: str, url: str | None) -> int:
    item = next((row for row in manifest["artifacts"] if row["id"] == artifact_id), None)
    if item is None:
        print(f"Unknown artifact id: {artifact_id}", file=sys.stderr)
        return 2
    if not url:
        print(
            "Provide --url to the exact owner-approved download URL "
            f"(official source hint: {item.get('official_source')})",
            file=sys.stderr,
        )
        return 2
    rel = item.get("ssd_path")
    if not rel or rel.endswith("/"):
        dest = ssd_root / (rel or "") / Path(url).name
    else:
        dest = ssd_root / rel
    digest = download_resumable(url, dest, expected_sha256=item.get("sha256"))
    print(json.dumps({"id": artifact_id, "path": str(dest), "sha256": digest}, indent=2))
    print("Record this sha256 into ARTIFACT_MANIFEST.json after owner review.", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="INDUS artifact acquisition (no auto-download)")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list")

    verify = sub.add_parser("verify")
    verify.add_argument("--ssd-root", type=Path, required=True)

    download = sub.add_parser("download")
    download.add_argument("--ssd-root", type=Path, required=True)
    download.add_argument("--artifact-id", required=True)
    download.add_argument("--url", help="Exact approved URL")
    download.add_argument(
        "--approve-download",
        action="store_true",
        help="Required acknowledgment — script refuses otherwise",
    )

    args = parser.parse_args(argv)
    manifest = load_manifest(args.manifest)
    if args.command == "download":
        if not args.approve_download:
            print("Refusing download without --approve-download (owner authorization).", file=sys.stderr)
            return 2
        return cmd_download(manifest, args.ssd_root, args.artifact_id, args.url)
    if args.command == "list":
        return cmd_list(manifest)
    return cmd_verify(manifest, args.ssd_root)



if __name__ == "__main__":
    raise SystemExit(main())
