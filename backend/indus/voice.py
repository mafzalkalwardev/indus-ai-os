"""Bounded local speech providers and opt-in WAV processing."""

import asyncio
from base64 import b64decode, b64encode
import io
import json
import re
import struct
import subprocess
import sys
from typing import Protocol
import wave

from fastapi import FastAPI, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from indus.memory import MemoryStore

MAX_WAV = 960_044  # 30 seconds of mono PCM16 at 16 kHz plus its header.
LANGUAGE = r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8}){0,3}$"


class VoiceError(RuntimeError):
    pass


class SpeechProvider(Protocol):
    async def capabilities(self) -> dict[str, list[str]]: ...
    async def transcribe(self, audio: bytes, language: str) -> str: ...
    async def synthesize(self, text: str, language: str) -> bytes: ...


class SpeakerProvider(Protocol):
    """An optional local diarization provider without authentication authority."""

    async def identify(self, audio: bytes) -> str | None: ...


POWERSHELL = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.Encoding]::UTF8
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
$synth = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $voices = @($synth.GetInstalledVoices() | Where-Object Enabled)
    $recognizers = @([System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers())
    if ($request.action -eq 'capabilities') {
        @{
            synthesize = @($voices | ForEach-Object { $_.VoiceInfo.Culture.Name } | Sort-Object -Unique)
            transcribe = @($recognizers | ForEach-Object { $_.Culture.Name } | Sort-Object -Unique)
        } | ConvertTo-Json -Compress
    } elseif ($request.action -eq 'synthesize') {
        $voice = $voices | Where-Object { $_.VoiceInfo.Culture.Name -eq $request.language } | Select-Object -First 1
        if (-not $voice) { throw 'No installed voice for requested locale' }
        $memory = [IO.MemoryStream]::new()
        try {
            $synth.SelectVoice($voice.VoiceInfo.Name)
            $format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(16000, 'Sixteen', 'Mono')
            $synth.SetOutputToAudioStream($memory, $format)
            $synth.Speak([string]$request.text)
            $synth.SetOutputToNull()
            @{ audio = [Convert]::ToBase64String($memory.ToArray()) } | ConvertTo-Json -Compress
        } finally { $memory.Dispose() }
    } elseif ($request.action -eq 'transcribe') {
        $recognizer = $recognizers | Where-Object { $_.Culture.Name -eq $request.language } | Select-Object -First 1
        if (-not $recognizer) { throw 'No installed recognizer for requested locale' }
        $engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new($recognizer)
        $memory = [IO.MemoryStream]::new([Convert]::FromBase64String($request.audio), $false)
        try {
            $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
            $engine.SetInputToWaveStream($memory)
            $result = $engine.Recognize()
            @{ text = [string]$result.Text } | ConvertTo-Json -Compress
        } finally {
            $engine.Dispose()
            $memory.Dispose()
        }
    }
} finally { $synth.Dispose() }
"""


class WindowsSpeech:
    async def run(self, action: str, **data):
        # The encoded command is constant code. Owner input goes only to stdin.
        command = b64encode(POWERSHELL.encode("utf-16-le")).decode("ascii")
        try:
            process = await asyncio.create_subprocess_exec(
                "powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", command,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError as error:
            raise VoiceError("Windows speech provider could not start") from error
        try:
            stdout, _ = await asyncio.wait_for(
                process.communicate(json.dumps({"action": action, **data}).encode("utf-8")), timeout=35,
            )
        except TimeoutError as error:
            raise VoiceError("Speech processing timed out") from error
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
        if process.returncode or len(stdout) > 6 * MAX_WAV:
            raise VoiceError("Windows speech could not process this request")
        try:
            return json.loads(stdout)
        except ValueError as error:
            raise VoiceError("Windows speech returned invalid data") from error

    async def capabilities(self):
        return await self.run("capabilities")

    async def transcribe(self, audio, language):
        result = await self.run("transcribe", audio=b64encode(audio).decode("ascii"), language=language)
        return result["text"]

    async def synthesize(self, text, language):
        result = await self.run("synthesize", text=text, language=language)
        stream = io.BytesIO()
        with wave.open(stream, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(b64decode(result["audio"], validate=True))
        return stream.getvalue()


def validate_wav(audio: bytes) -> bytes:
    if len(audio) > MAX_WAV:
        raise VoiceError("WAV exceeds the size limit")
    try:
        with wave.open(io.BytesIO(audio)) as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000):
                raise VoiceError("Send mono PCM16 WAV sampled at 16 kHz")
            count = wav.getnframes()
            if not 1 <= count <= 480_000:
                raise VoiceError("Send up to 30 seconds of audio")
            pcm = wav.readframes(count)
            if len(pcm) != 2 * count:
                raise VoiceError("Truncated WAV")
    except (wave.Error, EOFError) as error:
        raise VoiceError("Invalid PCM WAV") from error
    return pcm


def contains_voice(audio: bytes) -> bool:
    pcm = validate_wav(audio)
    # A simple local energy gate. Real-world noise rejection is provider dependent.
    for offset in range(0, len(pcm), 640):
        samples = pcm[offset:offset + 640]
        energy = sum(sample * sample for (sample,) in struct.iter_unpack("<h", samples))
        if energy > (len(samples) // 2) * 200**2:
            return True
    return False


class SynthesisInput(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    language: str = Field(pattern=LANGUAGE)


async def while_connected(request: Request, operation):
    task = asyncio.create_task(operation)
    try:
        while not task.done():
            await asyncio.wait({task}, timeout=.15)
            if not task.done() and await request.is_disconnected():
                raise HTTPException(499, "Request disconnected")
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def install_voice(app: FastAPI, store: MemoryStore, provider: SpeechProvider | None,
                  speaker: SpeakerProvider | None = None):
    slot = asyncio.Lock()

    async def require_language(operation: str, language: str):
        if provider is None:
            raise HTTPException(503, "No local speech provider is configured")
        verified = await provider.capabilities()
        if language not in verified[operation]:
            raise HTTPException(422, "The selected language is unavailable for this operation")
        return provider

    @app.get("/api/voice/capabilities")
    async def capabilities():
        if provider is None:
            return {"transcribe": [], "synthesize": [], "speaker_identification": False}
        try:
            return {**await provider.capabilities(), "speaker_identification": speaker is not None}
        except VoiceError as error:
            raise HTTPException(503, str(error)) from None

    @app.get("/api/voice/history")
    def history():
        return store.voice_history()

    @app.delete("/api/voice/history", status_code=204)
    def clear_history():
        store.clear_voice_history()

    @app.post("/api/voice/transcribe")
    async def transcribe(request: Request, language: str = Query(pattern=LANGUAGE),
                         wake_word: str | None = Query(default=None, min_length=1, max_length=40)):
        if slot.locked():
            raise HTTPException(409, "A voice request is already running")
        if request.headers.get("content-type") != "audio/wav":
            raise HTTPException(415, "Send audio/wav")
        payload = bytearray()
        async for chunk in request.stream():
            payload.extend(chunk)
            if len(payload) > MAX_WAV:
                raise HTTPException(413, "WAV exceeds the size limit")
        try:
            content = bytes(payload)
            if not await run_in_threadpool(contains_voice, content):
                return {"text": "", "speech_detected": False, "wake_word_matched": None}
        except VoiceError as error:
            raise HTTPException(422, str(error)) from None
        if slot.locked():
            raise HTTPException(409, "A voice request is already running")
        async with slot:
            try:
                selected = await require_language("transcribe", language)
                text = await while_connected(request, selected.transcribe(content, language))
            except VoiceError as error:
                raise HTTPException(503, str(error)) from None
            matched = bool(re.search(r"(?<!\w)" + re.escape(wake_word) + r"(?!\w)", text, re.I)) if wake_word else None
            if text and matched is not False:
                await run_in_threadpool(store.record_voice, "transcribe", language, text)
            result = {"text": text if matched is not False else "", "speech_detected": True,
                      "wake_word_matched": matched}
            if speaker is not None and text and matched is not False:
                result["speaker"] = await while_connected(request, speaker.identify(content))
            return result

    @app.post("/api/voice/synthesize")
    async def synthesize(request: Request, data: SynthesisInput):
        if not data.text.strip():
            raise HTTPException(422, "Enter text to synthesize")
        if slot.locked():
            raise HTTPException(409, "A voice request is already running")
        async with slot:
            try:
                selected = await require_language("synthesize", data.language)
                wav = await while_connected(request, selected.synthesize(data.text, data.language))
                await run_in_threadpool(validate_wav, wav)
            except VoiceError as error:
                raise HTTPException(503, str(error)) from None
            await run_in_threadpool(store.record_voice, "synthesize", data.language, data.text)
            return Response(wav, media_type="audio/wav")


def system_speech():
    return WindowsSpeech() if sys.platform == "win32" else None
