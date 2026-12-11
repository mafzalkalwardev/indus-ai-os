"""Isolated NVIDIA GPU discovery and offload planning for INDUS.

This package does not modify ManagedEngine or the CPU inference path.
Wire-up requires a separate integration review (see docs/cursor/GPU_INTEGRATION.md).
"""

from indus.gpu.detect import NvidiaGpuReport, detect_nvidia
from indus.gpu.offload import OffloadPlan, plan_offload
from indus.gpu.runtime import CudaRuntimeDiscovery, discover_cuda_llama

__all__ = [
    "CudaRuntimeDiscovery",
    "NvidiaGpuReport",
    "OffloadPlan",
    "detect_nvidia",
    "discover_cuda_llama",
    "plan_offload",
]
