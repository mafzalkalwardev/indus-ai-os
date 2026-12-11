"""Owner-approved, bounded capture of the Windows primary display."""

import asyncio
from base64 import b64decode, b64encode
import binascii
import json
import os
import re
import struct
import subprocess
import sys


MAX_PNG_BYTES = 4 * 1024 * 1024
POWERSHELL = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::ASCII
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
if ($bounds.Width -lt 1 -or $bounds.Height -lt 1 -or $bounds.Width -gt 4096 -or $bounds.Height -gt 2160) {
    throw 'Primary display dimensions are outside the supported bounds'
}
$bitmap = [System.Drawing.Bitmap]::new($bounds.Width, $bounds.Height)
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$memory = [System.IO.MemoryStream]::new()
try {
    $graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $bitmap.Save($memory, [System.Drawing.Imaging.ImageFormat]::Png)
    [Console]::Out.Write([Convert]::ToBase64String($memory.ToArray()))
} finally {
    $memory.Dispose()
    $graphics.Dispose()
    $bitmap.Dispose()
}
"""
SELECTED_DISPLAY_POWERSHELL = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::ASCII
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
$displayId = [string]$request.display_id
if ($displayId -notmatch '^\\\\\.\\DISPLAY[1-9][0-9]*$') { throw 'Invalid display identifier' }
$matchedScreens = @([System.Windows.Forms.Screen]::AllScreens | Where-Object { [string]::Equals($_.DeviceName, $displayId, [StringComparison]::Ordinal) })
if ($matchedScreens.Count -ne 1) { throw 'The selected display is not uniquely connected' }
$screen = $matchedScreens[0]
$bounds = $screen.Bounds
if ($bounds.Width -lt 1 -or $bounds.Height -lt 1 -or $bounds.Width -gt 4096 -or $bounds.Height -gt 2160) {
    throw 'Selected display dimensions are outside the supported bounds'
}
$bitmap = [System.Drawing.Bitmap]::new($bounds.Width, $bounds.Height)
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$memory = [System.IO.MemoryStream]::new()
try {
    $graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $bitmap.Save($memory, [System.Drawing.Imaging.ImageFormat]::Png)
    @{ display_id=$displayId; png=[Convert]::ToBase64String($memory.ToArray()) } | ConvertTo-Json -Compress
} finally {
    $memory.Dispose()
    $graphics.Dispose()
    $bitmap.Dispose()
}
"""
LIST_DISPLAYS_POWERSHELL = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::ASCII
Add-Type -AssemblyName System.Windows.Forms
$screens = @([System.Windows.Forms.Screen]::AllScreens | ForEach-Object {
    [pscustomobject]@{display_id=$_.DeviceName; primary=$_.Primary;
        width=$_.Bounds.Width; height=$_.Bounds.Height}
})
ConvertTo-Json -InputObject $screens -Compress
"""
WINDOWS_HELPER_ENV = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE")


class CaptureError(RuntimeError):
    pass


def helper_environment():
    return {key: os.environ[key] for key in WINDOWS_HELPER_ENV if key in os.environ}


def png_dimensions(png: bytes) -> tuple[int, int]:
    if len(png) > MAX_PNG_BYTES or png[:8] != b"\x89PNG\r\n\x1a\n":
        raise CaptureError("Windows display capture returned invalid image data")
    position = 8
    width = height = 0
    seen_data = seen_iend = False
    while position < len(png):
        if len(png) - position < 12:
            raise CaptureError("Windows display capture returned a truncated image")
        length = struct.unpack(">I", png[position:position + 4])[0]
        end = position + 12 + length
        if end > len(png):
            raise CaptureError("Windows display capture returned a truncated image")
        kind = png[position + 4:position + 8]
        content = png[position + 8:position + 8 + length]
        checksum = struct.unpack(">I", png[position + 8 + length:end])[0]
        if binascii.crc32(kind + content) & 0xffffffff != checksum:
            raise CaptureError("Windows display capture returned a corrupt image")
        if position == 8:
            if kind != b"IHDR" or length != 13:
                raise CaptureError("Windows display capture returned an invalid image header")
            width, height = struct.unpack(">II", content[:8])
        elif kind == b"IHDR":
            raise CaptureError("Windows display capture returned a duplicate image header")
        if kind == b"IDAT":
            seen_data = True
        elif seen_data and kind != b"IEND":
            raise CaptureError("Windows display capture returned invalid image chunks")
        if kind == b"IEND":
            if length or not seen_data or end != len(png):
                raise CaptureError("Windows display capture returned an invalid image end")
            seen_iend = True
            break
        if kind not in {b"IHDR", b"PLTE", b"IDAT", b"IEND"} and kind[:1].isupper():
            raise CaptureError("Windows display capture returned an unsupported critical image chunk")
        position = end
    if not seen_iend or not (1 <= width <= 4096 and 1 <= height <= 2160):
        raise CaptureError("Windows display capture returned unsupported dimensions or structure")
    return width, height


async def capture_primary_display():
    if sys.platform != "win32":
        raise CaptureError("Primary display capture requires Windows")
    command = b64encode(POWERSHELL.encode("utf-16-le")).decode("ascii")
    try:
        process = await asyncio.create_subprocess_exec(
            "powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", command,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as error:
        raise CaptureError("Windows display capture could not start") from error
    try:
        output, _ = await asyncio.wait_for(process.communicate(), timeout=6)
    except TimeoutError as error:
        raise CaptureError("Windows display capture timed out") from error
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    max_encoded = ((MAX_PNG_BYTES + 2) // 3) * 4
    if process.returncode or len(output) > max_encoded:
        raise CaptureError("Windows display capture did not complete within its size limit")
    try:
        png = b64decode(output.strip(), validate=True)
    except ValueError as error:
        raise CaptureError("Windows display capture returned invalid image data") from error
    width, height = png_dimensions(png)
    return {"png": b64encode(png).decode("ascii"), "width": width, "height": height,
            "scope": "primary-display"}


async def capture_selected_display(display_id: str):
    if sys.platform != "win32":
        raise CaptureError("Windows display capture requires Windows")
    if not re.fullmatch(r"\\\\\.\\DISPLAY[1-9][0-9]*", display_id):
        raise CaptureError("The selected display identifier is invalid")
    command = b64encode(SELECTED_DISPLAY_POWERSHELL.encode("utf-16-le")).decode("ascii")
    try:
        process = await asyncio.create_subprocess_exec(
            "powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
            "-EncodedCommand", command, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            env=helper_environment(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as error:
        raise CaptureError("Selected display capture could not start") from error
    payload = json.dumps({"display_id": display_id}).encode("utf-8")
    try:
        output, _ = await asyncio.wait_for(process.communicate(payload), timeout=6)
    except TimeoutError as error:
        raise CaptureError("Selected display capture timed out") from error
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    max_encoded = ((MAX_PNG_BYTES + 2) // 3) * 4 + 256
    if process.returncode or len(output) > max_encoded:
        raise CaptureError("Selected display capture did not complete within its size limit")
    try:
        result = json.loads(output)
        if not isinstance(result, dict) or result.get("display_id") != display_id:
            raise ValueError
        png = b64decode(result["png"], validate=True)
    except (KeyError, TypeError, ValueError) as error:
        raise CaptureError("Selected display capture returned invalid data") from error
    width, height = png_dimensions(png)
    return {"png": b64encode(png).decode("ascii"), "width": width, "height": height,
            "scope": "selected-display", "display_id": display_id}


async def list_connected_displays():
    if sys.platform != "win32":
        raise CaptureError("Windows display discovery requires Windows")
    command = b64encode(LIST_DISPLAYS_POWERSHELL.encode("utf-16-le")).decode("ascii")
    try:
        process = await asyncio.create_subprocess_exec(
            "powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
            "-EncodedCommand", command, stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            env=helper_environment(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as error:
        raise CaptureError("Windows display discovery could not start") from error
    try:
        output, _ = await asyncio.wait_for(process.communicate(), timeout=6)
    except TimeoutError as error:
        raise CaptureError("Windows display discovery timed out") from error
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode or len(output) > 8192:
        raise CaptureError("Windows display discovery failed within its size limit")
    try:
        screens = json.loads(output)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CaptureError("Windows display discovery returned invalid data") from error
    if not isinstance(screens, list) or not 1 <= len(screens) <= 16:
        raise CaptureError("Windows display discovery returned an unsupported screen count")
    result = []
    seen = set()
    for screen in screens:
        if not isinstance(screen, dict):
            raise CaptureError("Windows display discovery returned an invalid screen")
        display_id, width, height = screen.get("display_id"), screen.get("width"), screen.get("height")
        if (not isinstance(display_id, str) or not re.fullmatch(r"\\\\\.\\DISPLAY[1-9][0-9]*", display_id)
                or display_id in seen or not isinstance(screen.get("primary"), bool)
                or not isinstance(width, int) or isinstance(width, bool) or not 1 <= width <= 4096
                or not isinstance(height, int) or isinstance(height, bool) or not 1 <= height <= 2160):
            raise CaptureError("Windows display discovery returned an unsupported screen")
        seen.add(display_id)
        result.append({"display_id": display_id, "primary": screen["primary"],
                       "width": width, "height": height})
    return result
