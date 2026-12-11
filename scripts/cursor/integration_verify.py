#!/usr/bin/env python3
"""Disposable integration: merge Cursor onto Codex tip in a worktree; never touch Codex branch."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd or ROOT, text=True, capture_output=True, check=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--codex-ref", default="origin/codex/order-005-intelligence")
    parser.add_argument("--cursor-ref", default="HEAD")
    parser.add_argument("--work", type=Path, default=ROOT / "runtime-data" / "integration-workspace")
    args = parser.parse_args(argv)

    work = args.work.resolve()
    report: dict = {
        "started_at": datetime.now(UTC).isoformat(),
        "codex_ref": args.codex_ref,
        "cursor_ref": args.cursor_ref,
        "work": str(work),
        "steps": [],
        "rollback": [
            f'git -C "{ROOT}" worktree remove --force "{work}"',
            "Codex remote/local branches are not modified by this script.",
        ],
        "integration_commands": [
            f'git fetch origin',
            f'git worktree add --detach "{work}" {args.codex_ref}',
            f'git -C "{work}" merge --no-edit {args.cursor_ref}',
            f'python -m pytest -q tests/cursor',
            f'git worktree remove --force "{work}"',
        ],
    }

    # Cleanup prior attempt
    listed = run(["git", "worktree", "list", "--porcelain"])
    if str(work) in listed.stdout.replace("/", "\\") or str(work) in listed.stdout:
        run(["git", "worktree", "remove", "--force", str(work)])
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)

    add = run(["git", "worktree", "add", "--detach", str(work), args.codex_ref])
    report["steps"].append({"step": "worktree_add", "ok": add.returncode == 0, "stderr": add.stderr[-600:]})
    if add.returncode != 0:
        _write(report)
        return 1

    # Ensure cursor ref is reachable; merge by SHA from this repo
    cursor_sha = run(["git", "rev-parse", args.cursor_ref])
    if cursor_sha.returncode != 0:
        report["steps"].append({"step": "resolve_cursor", "ok": False, "stderr": cursor_sha.stderr})
        run(["git", "worktree", "remove", "--force", str(work)])
        _write(report)
        return 1
    sha = cursor_sha.stdout.strip()
    merge = run(["git", "merge", "--no-edit", "--no-ff", sha], cwd=work)
    report["steps"].append({
        "step": "merge_cursor",
        "ok": merge.returncode == 0,
        "cursor_sha": sha,
        "stdout": merge.stdout[-1000:],
        "stderr": merge.stderr[-1000:],
    })
    if merge.returncode != 0:
        status = run(["git", "status", "--porcelain"], cwd=work)
        report["conflicts"] = status.stdout.splitlines()
        run(["git", "merge", "--abort"], cwd=work)
        run(["git", "worktree", "remove", "--force", str(work)])
        _write(report)
        return 2

    python = ROOT / ".venv" / "Scripts" / "python.exe"
    if not python.exists():
        python = Path(sys.executable)
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(work / "backend"), str(work)])
    test = subprocess.run(
        [str(python), "-m", "pytest", "-q", "tests/cursor", "--tb=line"],
        cwd=work,
        text=True,
        capture_output=True,
        check=False,
        env=env,
    )
    report["steps"].append({
        "step": "pytest_cursor",
        "ok": test.returncode == 0,
        "stdout_tail": test.stdout[-1500:],
        "stderr_tail": test.stderr[-800:],
    })
    report["passed"] = all(s["ok"] for s in report["steps"])
    report["finished_at"] = datetime.now(UTC).isoformat()
    _write(report)
    print(json.dumps(report, indent=2))

    run(["git", "worktree", "remove", "--force", str(work)])
    return 0 if report["passed"] else 1


def _write(report: dict) -> None:
    out = ROOT / "docs" / "cursor" / "integration-verify-latest.json"
    try:
        out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    except OSError:
        pass


if __name__ == "__main__":
    raise SystemExit(main())
