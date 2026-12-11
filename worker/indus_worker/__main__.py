"""CLI: python -m worker.indus_worker"""

from __future__ import annotations

import argparse
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="INDUS portable worker scaffold")
    parser.add_argument("--state-dir", type=Path, default=Path("runtime-data/worker"))
    parser.add_argument("--name", default="portable-worker")
    parser.add_argument("--demo", action="store_true", help="Run in-process simulated master demo")
    args = parser.parse_args()
    if not args.demo:
        print("Worker scaffold ready. Use --demo for in-process mesh pairing demo.")
        print("Service installation requires separate administrator approval.")
        return 0

    from indus.mesh.master import MeshMaster
    from indus.mesh.types import MeshTask
    from worker.indus_worker.runtime import PortableWorker, WorkerConfig

    secret = "demo-enrollment-secret"
    master = MeshMaster(args.state_dir / "master", enrollment_secret=secret)
    worker = PortableWorker(
        WorkerConfig(
            master_url="loopback://demo",
            worker_name=args.name,
            enrollment_secret=secret,
            state_dir=args.state_dir / "worker",
        ),
        master_adapter=master,
    )
    worker.pair()
    worker.heartbeat()
    task = MeshTask(task_id="demo-1", role="tester", payload={"probe": True})
    master.submit_task(task)
    master.assign_pending()
    result = worker.execute_bounded(task.task_id, lambda payload: {"ok": True, "payload": payload}, task.payload)
    worker.shutdown()
    print({"paired": True, "result": result, "status": worker.status.to_dict()})
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
