"""Read-only Windows memory and graphics probes."""

import ctypes as ct
from ctypes import wintypes as wt
from uuid import UUID

from indus.hardware import GPU


class MemoryStatus(ct.Structure):
    _fields_ = [("length", wt.DWORD), ("load", wt.DWORD)] + [
        (name, ct.c_uint64) for name in (
            "total", "available", "page_total", "page_available",
            "virtual_total", "virtual_available", "extended_available",
        )
    ]


class AdapterDescription(ct.Structure):
    _fields_ = [
        ("name", ct.c_wchar * 128),
        ("vendor", wt.UINT), ("device", wt.UINT),
        ("subsystem", wt.UINT), ("revision", wt.UINT),
        ("dedicated_video", ct.c_size_t), ("dedicated_system", ct.c_size_t),
        ("shared_system", ct.c_size_t), ("luid", wt.DWORD * 2), ("flags", wt.UINT),
    ]


class Architecture(ct.Structure):
    _fields_ = [
        ("node", wt.UINT), ("tiled", wt.BOOL), ("uma", wt.BOOL),
        ("cache_coherent_uma", wt.BOOL), ("isolated_mmu", wt.BOOL),
    ]


def memory() -> tuple[int | None, int | None]:
    status = MemoryStatus(length=ct.sizeof(MemoryStatus))
    if not ct.WinDLL("kernel32", winmode=0x800).GlobalMemoryStatusEx(ct.byref(status)):
        return None, None
    return status.total, status.available


def _com(pointer, slot, result, *arguments):
    table = ct.cast(pointer, ct.POINTER(ct.POINTER(ct.c_void_p))).contents
    return ct.WINFUNCTYPE(result, ct.c_void_p, *arguments)(table[slot])


def _release(pointer):
    _com(pointer, 2, wt.ULONG)(pointer)


def _is_uma(create_device, adapter) -> bool | None:
    # ID3D12Device, minimum feature level 11_0.
    iid = UUID("189819f1-1db6-4b57-be54-1821339b85f7").bytes_le
    device = ct.c_void_p()
    if create_device(adapter, 0xb000, iid, ct.byref(device)) < 0:
        return None
    try:
        architecture = Architecture()
        check_feature = _com(device, 13, ct.c_long, ct.c_int, ct.c_void_p, wt.UINT)
        # D3D12_FEATURE_ARCHITECTURE1
        if check_feature(device, 16, ct.byref(architecture), ct.sizeof(architecture)) < 0:
            return None
        return bool(architecture.uma)
    finally:
        _release(device)


def gpus() -> tuple[GPU, ...] | None:
    try:
        create_factory = ct.WinDLL("dxgi", winmode=0x800).CreateDXGIFactory1
        create_device = ct.WinDLL("d3d12", winmode=0x800).D3D12CreateDevice
    except (OSError, AttributeError):
        return None
    create_factory.argtypes = [ct.c_char_p, ct.POINTER(ct.c_void_p)]
    create_device.argtypes = [ct.c_void_p, ct.c_int, ct.c_char_p, ct.POINTER(ct.c_void_p)]
    # IDXGIFactory1
    iid = UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le
    factory = ct.c_void_p()
    if create_factory(iid, ct.byref(factory)) < 0:
        return None
    adapters = []
    try:
        enumerate_adapter = _com(factory, 12, ct.c_long, wt.UINT, ct.POINTER(ct.c_void_p))
        for index in range(64):
            adapter = ct.c_void_p()
            result = enumerate_adapter(factory, index, ct.byref(adapter))
            if result & 0xffffffff == 0x887a0002:  # DXGI_ERROR_NOT_FOUND
                return tuple(adapters)
            if result < 0:
                return None
            try:
                description = AdapterDescription()
                get_description = _com(adapter, 10, ct.c_long, ct.POINTER(AdapterDescription))
                if get_description(adapter, ct.byref(description)) < 0:
                    return None
                if description.flags & 2:  # DXGI_ADAPTER_FLAG_SOFTWARE
                    continue
                uma = _is_uma(create_device, adapter)
                dedicated = None if uma is None else 0 if uma else description.dedicated_video
                adapters.append(GPU(description.name, uma, dedicated, description.shared_system))
            finally:
                _release(adapter)
    finally:
        _release(factory)
    return None
