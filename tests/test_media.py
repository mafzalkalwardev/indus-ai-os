import io
import os
import shutil
import struct
import subprocess
import sys
import wave
import zipfile
import zlib

from fastapi.testclient import TestClient
import pytest

from indus.main import create_app
from indus.media import DOCX, MAX_MEDIA, MediaStudio


def picture():
    def chunk(kind, content):
        return (struct.pack(">I", len(content)) + kind + content
                + struct.pack(">I", zlib.crc32(kind + content)))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\x00" + b"\x0d\x94\x88" * 8) * 8)) + chunk(b"IEND", b""))


def text_picture():
    glyphs = {
        "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
        "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
        "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
        "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
        "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    }
    scale, margin, text = 12, 24, "INDUS"
    width = margin * 2 + len(text) * 6 * scale
    height = margin * 2 + 7 * scale
    rows = [bytearray(b"\xff" * (width * 3)) for _ in range(height)]
    for letter_index, letter in enumerate(text):
        for y, line in enumerate(glyphs[letter]):
            for x, pixel in enumerate(line):
                if pixel == "1":
                    left = margin + (letter_index * 6 + x) * scale
                    top = margin + y * scale
                    for row in rows[top:top + scale]:
                        row[left * 3:(left + scale) * 3] = b"\x00" * (scale * 3)

    def chunk(kind, content):
        return (struct.pack(">I", len(content)) + kind + content
                + struct.pack(">I", zlib.crc32(kind + content)))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    pixels = b"".join(b"\x00" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


def document(content):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", content)
    return output.getvalue()


def client_for(tmp_path, studio=None):
    return TestClient(create_app(tmp_path, media_studio=studio), base_url="http://127.0.0.1:8765")


def post(client, operation, content, mime):
    return client.post("/api/media/transform/" + operation, content=content, headers={"Content-Type": mime})


def test_documents_and_provider_boundaries(tmp_path):
    class Generator:
        async def generate(self, _prompt):
            return picture()

    client = client_for(tmp_path, MediaStudio(generation=Generator()))
    assert post(client, "document", "Résumé".encode(), "text/plain").json()["text"] == "Résumé"
    docx = document('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    '<w:p><w:r><w:t>Local document</w:t></w:r></w:p></w:document>')
    assert post(client, "document", docx, DOCX).json()["text"] == "Local document"
    assert post(client, "document", document("<!DOCTYPE bad><doc/>"), DOCX).status_code == 422
    assert post(client, "document", b"x" * (MAX_MEDIA + 1), "text/plain").status_code == 413
    assert post(client, "describe", picture(), "image/png").status_code == 503
    assert client.post("/api/media/generate", json={"prompt": "A fixture"}).content == picture()


@pytest.mark.skipif(not os.getenv("INDUS_TEST_FFMPEG"), reason="Requires opt-in and installed FFmpeg")
def test_live_ffmpeg_thumbnail_audio_video(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg, "FFmpeg not installed"
    client = client_for(tmp_path)
    thumb = post(client, "thumbnail", picture(), "image/png")
    assert thumb.status_code == 200, thumb.text if thumb.status_code != 200 else ""
    assert thumb.content.startswith(b"\x89PNG")
    assert post(client, "thumbnail", b"invalid", "image/png").status_code == 422

    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((2, 2, 8000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x10\x00\x11\x00" * 4000)
    audio = post(client, "audio", output.getvalue(), "audio/wav")
    assert audio.status_code == 200, audio.text if audio.status_code != 200 else ""
    with wave.open(io.BytesIO(audio.content)) as wav:
        assert wav.getnchannels() == 1 and wav.getframerate() == 16000
    video = tmp_path / "sample.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=c=teal:s=96x72:d=1",
                    "-c:v", "mpeg4", "-threads", "1", str(video)], check=True, timeout=15)
    clip = post(client, "clip", video.read_bytes(), "video/mp4")
    assert clip.status_code == 200, clip.text if clip.status_code != 200 else ""
    assert clip.content[4:8] == b"ftyp"
    still = post(client, "thumbnail", video.read_bytes(), "video/mp4")
    assert still.status_code == 200, still.text if still.status_code != 200 else ""
    assert still.content.startswith(b"\x89PNG")


@pytest.mark.skipif(not os.getenv("INDUS_TEST_TESSERACT"), reason="Requires opt-in and installed Linux Tesseract")
def test_live_tesseract_reads_generated_fixture(tmp_path):
    assert sys.platform == "linux"
    assert shutil.which("ffmpeg") and shutil.which("tesseract")
    client = client_for(tmp_path)
    capabilities = client.get("/api/media/capabilities").json()
    assert capabilities["ocr"] is True and capabilities["ocr_language"] == "eng"
    result = post(client, "ocr", text_picture(), "image/png")
    assert result.status_code == 200, result.text
    assert result.json()["text"].strip() == "INDUS"


@pytest.mark.skipif(sys.platform != "win32" or not os.getenv("INDUS_TEST_WINDOWS_OCR"),
                    reason="Requires opt-in and installed Windows en-US OCR and FFmpeg")
def test_live_windows_ocr_recognizes_generated_fixture(tmp_path):
    script = (
        "Add-Type -AssemblyName System.Drawing; "
        "$bitmap=[Drawing.Bitmap]::new(640,160); "
        "$graphics=[Drawing.Graphics]::FromImage($bitmap); "
        "$font=[Drawing.Font]::new('Arial',36); "
        "$graphics.Clear([Drawing.Color]::White); "
        "$graphics.DrawString('Indus portable runtime',$font,[Drawing.Brushes]::Black,10,20); "
        "$bitmap.Save('fixture.png',[Drawing.Imaging.ImageFormat]::Png); "
        "$graphics.Dispose(); $bitmap.Dispose(); $font.Dispose()"
    )
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   cwd=tmp_path, check=True, timeout=10)
    client = client_for(tmp_path)
    assert client.get("/api/media/capabilities").json()["ocr_language"] == "en-US"
    result = post(client, "ocr", (tmp_path / "fixture.png").read_bytes(), "image/png")
    assert result.status_code == 200, result.text
    assert result.json()["text"] == "Indus portable runtime"
