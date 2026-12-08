"""Bounded local media and document transforms."""

import asyncio
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Protocol
from xml.etree import ElementTree
import zipfile

MAX_MEDIA = 8 * 1024**2
MAX_OUTPUT = 12 * 1024**2
MAX_DOCUMENT = 256 * 1024
DOCX_TEXT = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
DOCX_PARAGRAPH = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"

FORMATS = {
    "image/png": ("png_pipe", ".png"),
    "image/jpeg": ("mjpeg", ".jpg"),
    "audio/wav": ("wav", ".wav"),
    "video/mp4": ("mov", ".mp4"),
}
FILTER = "scale=w='min(640,iw)':h='min(640,ih)':force_original_aspect_ratio=decrease"
VIDEO_FILTER = FILTER + ":force_divisible_by=2"
OPERATIONS = {
    "thumbnail": ({"image/png", "image/jpeg", "video/mp4"}, ".png", "image/png",
                  ["-map", "0:v:0", "-frames:v", "1", "-vf", FILTER, "-c:v", "png"]),
    "audio": ({"audio/wav", "video/mp4"}, ".wav", "audio/wav",
              ["-map", "0:a:0", "-t", "15", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le"]),
    "clip": ({"video/mp4"}, ".mp4", "video/mp4",
             ["-map", "0:v:0", "-map", "0:a?", "-t", "12", "-vf", VIDEO_FILTER,
              "-c:v", "mpeg4", "-q:v", "5", "-c:a", "aac", "-movflags", "+faststart"]),
}
TEXT = "text/plain"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class MediaError(ValueError):
    pass


class VisionProvider(Protocol):
    async def describe(self, image: bytes, media_type: str, prompt: str) -> str: ...


class GenerationProvider(Protocol):
    async def generate(self, prompt: str) -> bytes: ...


def valid_media(data: bytes, kind: str):
    recognized = {
        "image/png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/jpeg": data.startswith(b"\xff\xd8\xff"),
        "audio/wav": data[:4] == b"RIFF" and data[8:12] == b"WAVE",
        "video/mp4": data[4:8] == b"ftyp",
    }
    if not recognized.get(kind):
        raise MediaError("Input signature does not match the selected format")


def extract_text(data: bytes, kind: str):
    if kind in {TEXT, "text/markdown"}:
        if len(data) > MAX_DOCUMENT:
            raise MediaError("Text documents are limited to 256 KiB")
        try:
            return data.decode("utf-8-sig")
        except UnicodeError as error:
            raise MediaError("Text needs UTF-8 encoding") from error
    if kind != DOCX:
        raise MediaError("Choose a UTF-8 text, Markdown or DOCX file")
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            if len(archive.infolist()) > 2048:
                raise MediaError("DOCX has too many archive members")
            entry = archive.getinfo("word/document.xml")
            if entry.file_size > MAX_DOCUMENT or entry.flag_bits & 1:
                raise MediaError("DOCX text part is too large or encrypted")
            xml = archive.read(entry)
        if b"<!" in xml or b"\0" in xml:
            raise MediaError("DOCX XML declarations and non-UTF-8 data are unsupported")
        root = ElementTree.fromstring(xml)
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError) as error:
        raise MediaError("DOCX content could not be parsed") from error
    return "\n".join("".join(node.text or "" for node in paragraph.iter(DOCX_TEXT))
                     for paragraph in root.iter(DOCX_PARAGRAPH))


async def run_process(*args, cwd: Path, timeout: int):
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        process = await asyncio.create_subprocess_exec(
            *args, cwd=cwd, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL, **options,
        )
    except OSError as error:
        raise MediaError("The selected local media executable could not start") from error
    try:
        if await asyncio.wait_for(process.wait(), timeout) != 0:
            raise MediaError("The selected local media executable could not process this input")
    except TimeoutError as error:
        raise MediaError("Media operation timed out") from error
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


class MediaStudio:
    def __init__(self, *, ffmpeg=None, tesseract=None, vision=None, generation=None):
        self.ffmpeg = ffmpeg or shutil.which("ffmpeg")
        self.tesseract = tesseract or shutil.which("tesseract")
        self.vision = vision
        self.generation = generation

    def capabilities(self):
        return {"transforms": list(OPERATIONS) if self.ffmpeg else [], "document_text": True,
                "ocr": bool(self.tesseract and self.ffmpeg),
                "vision": self.vision is not None and bool(self.ffmpeg),
                "generation": self.generation is not None}

    async def transform(self, operation: str, data: bytes, kind: str):
        if not self.ffmpeg:
            raise MediaError("FFmpeg is unavailable")
        compatible, suffix, output_kind, options = OPERATIONS[operation]
        if kind not in compatible:
            raise MediaError("This input format is unavailable for the selected transform")
        valid_media(data, kind)
        demuxer, input_suffix = FORMATS[kind]
        with TemporaryDirectory(prefix="indus-media-") as folder:
            root = Path(folder)
            source = root / ("input" + input_suffix)
            target = root / ("output" + suffix)
            await asyncio.to_thread(source.write_bytes, data)
            mov = ["-enable_drefs", "0", "-use_absolute_path", "0"] if demuxer == "mov" else []
            await run_process(
                self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
                "-max_alloc", "67108864", "-filter_threads", "1", "-threads", "1",
                "-max_pixels", "12000000", "-protocol_whitelist", "file,pipe", "-f", demuxer, *mov,
                "-i", source, "-map_metadata", "-1", "-map_chapters", "-1",
                *options, "-threads", "1", "-fs", str(MAX_OUTPUT), target,
                cwd=root, timeout=20,
            )
            if not target.is_file() or not 0 < target.stat().st_size < MAX_OUTPUT:
                raise MediaError("Media output was missing or exceeded its limit")
            return await asyncio.to_thread(target.read_bytes), output_kind

    async def ocr(self, data: bytes, kind: str):
        if self.tesseract is None:
            raise MediaError("Tesseract OCR is unavailable")
        if kind not in {"image/png", "image/jpeg"}:
            raise MediaError("OCR accepts PNG or JPEG images")
        # Normalize the input through the bounded decoder first.
        png, _ = await self.transform("thumbnail", data, kind)
        with TemporaryDirectory(prefix="indus-ocr-") as folder:
            root = Path(folder)
            source = root / "image.png"
            target = root / "output"
            source.write_bytes(png)
            await run_process(self.tesseract, source, target, "-l", "eng", cwd=root, timeout=15)
            output = target.with_suffix(".txt")
            if not output.is_file() or output.stat().st_size > MAX_DOCUMENT:
                raise MediaError("OCR output was missing or exceeded its limit")
            return output.read_text(encoding="utf-8")
