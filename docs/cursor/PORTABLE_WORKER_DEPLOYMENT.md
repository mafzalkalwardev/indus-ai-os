# Portable Worker Deployment (C003)

## Scaffold

`worker/` provides a relocatable worker package. Development uses in-process `MeshMaster` pairing (`python -m worker.indus_worker --demo`).

## Capabilities (target)

Portable execution, explicit pairing, hardware detection, authorized inference hooks, approved tasks, optional model cache, integrity checks, admission, graceful shutdown, reconnect, local cancel, visible workloads.

## Persistence / services

**Default: no background service installation.**

Optional administrator-managed Windows service / Linux unit requires:

1. Explicit IT/owner authorization  
2. Least privilege account  
3. Visible status + stop/uninstall controls  
4. No silent deployment on institutional PCs  

## Wake-on-LAN / PXE

Documented for future use only. C003 **does not** send WoL packets or modify DHCP/PXE/BIOS.
