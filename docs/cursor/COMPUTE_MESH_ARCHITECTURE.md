# INDUS Compute Mesh Architecture (C003)

## Topology (intended)

Master INDUS on portable SSD ↔ explicitly enrolled workers over Ethernet.

## Implemented foundation

| Component | Module |
| --- | --- |
| Master identity, enrollment, auth, heartbeat, revoke, audit | `indus.mesh.master` |
| Scheduler (independent tasks, resource-aware) | `indus.mesh.scheduler` |
| Simulated loopback workers | `indus.mesh.simulated_worker` |
| Artifact manifests + SHA-256 transfer | `indus.mesh.artifacts` |
| Portable worker scaffold | `worker/indus_worker` |

## Security

- Enrollment secret required
- Token auth per heartbeat/task
- No network-wide discovery
- No vault/credential task payloads
- Private artifacts banned from distribution
- Worker operation is visible (`worker-status.json`)

## Simulation

Scheduler can simulate 1/2/4/8/16/32 workers. Live multi-host = Milestone F (pending authorization).
