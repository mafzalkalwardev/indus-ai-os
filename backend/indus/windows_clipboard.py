"""Windows clipboard writer, invoked only by the approved local broker."""

import ctypes as c
from ctypes import wintypes as w
import sys


MAX_BYTES = 32 * 1024


def write_text(text: str):
    user = c.WinDLL("user32", use_last_error=True, winmode=0x800)
    kernel = c.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, c.c_int, c.c_int,
                                     c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    user.CreateWindowExW.restype = w.HWND
    user.DestroyWindow.argtypes = [w.HWND]
    user.OpenClipboard.argtypes = [w.HWND]
    user.SetClipboardData.argtypes = [w.UINT, w.HANDLE]
    user.SetClipboardData.restype = w.HANDLE
    user.RegisterClipboardFormatW.argtypes = [w.LPCWSTR]
    kernel.GlobalAlloc.argtypes = [w.UINT, c.c_size_t]
    kernel.GlobalAlloc.restype = w.HGLOBAL
    kernel.GlobalLock.argtypes = [w.HGLOBAL]
    kernel.GlobalLock.restype = w.LPVOID
    kernel.GlobalUnlock.argtypes = [w.HGLOBAL]
    kernel.GlobalFree.argtypes = [w.HGLOBAL]
    kernel.GlobalFree.restype = w.HGLOBAL

    def checked(result):
        if not result:
            raise c.WinError(c.get_last_error())
        return result

    handle = checked(user.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None))
    pending = []
    try:
        private = checked(user.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing"))
        for fmt, value in ((private, b"\x00"), (13, text.encode("utf-16-le") + b"\x00\x00")):
            block = checked(kernel.GlobalAlloc(0x0002, len(value)))  # GMEM_MOVEABLE
            pending.append((fmt, block))
            target = checked(kernel.GlobalLock(block))
            try:
                c.memmove(target, value, len(value))
            finally:
                kernel.GlobalUnlock(block)
        checked(user.OpenClipboard(handle))
        try:
            checked(user.EmptyClipboard())
            while pending:
                fmt, block = pending[0]
                checked(user.SetClipboardData(fmt, block))
                pending.pop(0)  # Windows owns this block after a successful write.
        finally:
            user.CloseClipboard()
    finally:
        for _, block in pending:
            kernel.GlobalFree(block)
        user.DestroyWindow(handle)


def main():
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    if sys.platform != "win32" or not raw or len(raw) > MAX_BYTES or b"\x00" in raw:
        raise ValueError("Expected bounded nonempty Windows clipboard text")
    write_text(raw.decode("utf-8"))


if __name__ == "__main__":
    main()
