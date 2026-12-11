#!/usr/bin/env python3
"""Local multi-process mesh verification harness (loopback only)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from indus.mesh.process_runtime import run_mesh_process_scenario


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", type=Path, default=ROOT / "runtime-data" / "mesh-multiprocess")
    args = parser.parse_args(argv)
    report = run_mesh_process_scenario(args.work)
    print(json.dumps(report.to_dict(), indent=2))
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
