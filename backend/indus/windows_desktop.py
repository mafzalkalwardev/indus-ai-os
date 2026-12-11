"""Ask Explorer to select a broker-validated workspace file."""

import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import sys


def reveal_file(path: Path):
    shell = c.WinDLL("shell32", winmode=0x800)
    ole = c.WinDLL("ole32", winmode=0x800)
    ole.CoInitializeEx.argtypes = [w.LPVOID, w.DWORD]
    ole.CoTaskMemFree.argtypes = [w.LPVOID]
    shell.SHParseDisplayName.argtypes = [w.LPCWSTR, w.LPVOID, c.POINTER(w.LPVOID), w.DWORD, w.LPVOID]
    shell.SHOpenFolderAndSelectItems.argtypes = [w.LPVOID, w.UINT, w.LPVOID, w.DWORD]

    def checked(result):
        if result < 0:
            raise OSError("Windows Explorer could not select the workspace file")

    checked(ole.CoInitializeEx(None, 2))  # COINIT_APARTMENTTHREADED
    item = w.LPVOID()
    try:
        checked(shell.SHParseDisplayName(str(path), None, c.byref(item), 0, None))
        checked(shell.SHOpenFolderAndSelectItems(item, 0, None, 0))
    finally:
        ole.CoTaskMemFree(item)
        ole.CoUninitialize()


def main():
    data = sys.stdin.buffer.read(4097)
    if sys.platform != "win32" or not data or len(data) > 4096:
        raise ValueError("Expected a bounded Windows workspace path")
    path = Path(data.decode("utf-8"))
    if not path.is_absolute() or not path.is_file():
        raise ValueError("Expected a workspace file")
    reveal_file(path)


if __name__ == "__main__":
    main()
