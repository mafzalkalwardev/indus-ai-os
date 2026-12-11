#!/usr/bin/env python3
"""Owner approval sidecar for continuation goals.

Does NOT set grants_execution. Writes data/approvals/continuation-approval.json
after interactive confirmation. The trusted CONTINUATION_PACKAGE.json stays
approved=false in git; runtime may honor the sidecar when owner-authenticated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=ROOT / "knowledge/trusted/CONTINUATION_PACKAGE.json")
    parser.add_argument("--out", type=Path, default=ROOT / "runtime-data/approvals/continuation-approval.json")
    parser.add_argument("--owner-name", required=True)
    parser.add_argument("--i-authorize", action="store_true", help="Required explicit flag")
    parser.add_argument("--goal-ids", nargs="*", help="Subset of remaining goal ids; default none")
    args = parser.parse_args(argv)

    if not args.i_authorize:
        print("Refusing: pass --i-authorize after reviewing the package.", file=sys.stderr)
        return 2

    raw = args.package.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if data.get("grants_execution") is True:
        print("Package grants_execution=true is forbidden.", file=sys.stderr)
        return 2

    allowed = {goal["id"] for goal in data.get("remaining_goals", []) if isinstance(goal, dict)}
    selected = list(args.goal_ids or [])
    for goal_id in selected:
        if goal_id not in allowed:
            print(f"Unknown goal id: {goal_id}", file=sys.stderr)
            return 2

    payload = {
        "package_id": data.get("package_id"),
        "package_sha256": hashlib.sha256(raw).hexdigest(),
        "approved_at": datetime.now(UTC).isoformat(),
        "owner_name": args.owner_name,
        "approved_goal_ids": selected,
        "grants_execution": False,
        "note": "Sidecar approval only. Does not weaken vault/auth. Trusted package file unchanged.",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    print(
        "Trusted CONTINUATION_PACKAGE.json left with approved=false. "
        "Pass approval sidecar path to the engineer launcher when ready.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
