"""Compute mesh, scheduler, artifacts, and portable worker fixtures."""

from pathlib import Path
import time

import pytest

from indus.mesh.artifacts import ArtifactDistributor
from indus.mesh.master import MeshMaster, MeshSecurityError
from indus.mesh.scheduler import MeshScheduler
from indus.mesh.simulated_worker import enroll_simulated
from indus.mesh.types import MeshTask, WorkerCapabilities
from worker.indus_worker.runtime import PortableWorker, WorkerConfig


def test_mesh_enroll_schedule_recover_revoke(tmp_path: Path):
    secret = "ok-secret"
    master = MeshMaster(tmp_path / "mesh", heartbeat_timeout=0.3, enrollment_secret=secret)
    caps = WorkerCapabilities(28, 10 * 1024**3, 6 * 1024**3, gpus=["RTX 4060"], roles=["software_developer", "tester"])
    w1 = enroll_simulated(master, "node-1", caps, secret)
    w1.pulse(caps)
    with pytest.raises(MeshSecurityError):
        master.enroll_worker("evil", caps, enrollment_secret="nope")

    task = MeshTask("job-1", "software_developer", {"file": "app.py"}, required_ram_bytes=1024, required_vram_bytes=0)
    master.submit_task(task)
    assigned = master.assign_pending()
    assert assigned and assigned[0].assigned_worker == w1.worker_id
    w1.pull_and_run(assigned[0])
    assert master.tasks["job-1"].status == "succeeded"

    # Disconnect recovery
    w2 = enroll_simulated(master, "node-2", caps, secret)
    w2.pulse(caps)
    t2 = MeshTask("job-2", "tester", {"x": 1})
    master.submit_task(t2)
    master.assign_pending()
    time.sleep(0.35)
    recovered = master.recover_disconnected()
    assert "job-2" in recovered
    assert master.tasks["job-2"].status == "pending"

    master.revoke(w1.worker_id)
    with pytest.raises(MeshSecurityError):
        w1.pulse(caps)


def test_scheduler_scales_and_overhead(tmp_path: Path):
    sched = MeshScheduler()
    for count in (1, 2, 4, 8, 16, 32):
        workers = sched.simulate_pool(count)
        tasks = [MeshTask(f"t{i}", "tester", {}, required_ram_bytes=10) for i in range(count)]
        assigned = sched.assign(tasks, workers)
        assert len(assigned) == count
        assert sched.last_overhead_ms >= 0


def test_artifact_distribution_and_ban(tmp_path: Path):
    dist = ArtifactDistributor(tmp_path / "cache", quota_bytes=1024**2)
    artifact = tmp_path / "model-meta.txt"
    artifact.write_text("meta", encoding="utf-8")
    manifest = dist.build_manifest(artifact, name="meta", version="1")
    path = dist.transfer(artifact, manifest, "w1")
    assert path.exists()
    # duplicate
    assert dist.transfer(artifact, manifest, "w1") == path
    banned = tmp_path / "owner-auth.json"
    banned.write_text("{}", encoding="utf-8")
    with pytest.raises(PermissionError):
        dist.transfer(banned, dist.build_manifest(banned, name="auth", version="1"), "w1")


def test_portable_worker_demo(tmp_path: Path):
    secret = "pair-secret"
    master = MeshMaster(tmp_path / "master", enrollment_secret=secret)
    worker = PortableWorker(
        WorkerConfig("loopback://x", "pw", secret, tmp_path / "worker"),
        master_adapter=master,
    )

    worker.pair()
    worker.heartbeat()
    task = MeshTask("pw-1", "tester", {"n": 1})
    master.submit_task(task)
    master.assign_pending()
    result = worker.execute_bounded("pw-1", lambda payload: {"ok": True, "n": payload["n"]}, task.payload)
    assert result["ok"] is True
    worker.shutdown()
    assert (tmp_path / "worker" / "worker-status.json").exists()
