import asyncio
import io
import os
import sys
import wave

from fastapi.testclient import TestClient
import pytest

from indus.main import create_app
from indus.voice import MAX_WAV, WindowsSpeech, contains_voice, while_connected


def wav(sample=1000):
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        stream.writeframes(sample.to_bytes(2, "little", signed=True) * 800)
    return output.getvalue()


class SpeechFixture:
    async def capabilities(self):
        return {"synthesize": ["en-US"], "transcribe": ["en-US"]}

    async def synthesize(self, text, language):
        return wav()

    async def transcribe(self, audio, language):
        return "Hey Indus, take a note"


def test_voice_adapter_history_and_wake_word(tmp_path):
    options = {"base_url": "http://127.0.0.1:8765"}
    client = TestClient(create_app(tmp_path, voice_factory=SpeechFixture), **options)
    audio = {"content": wav(), "headers": {"Content-Type": "audio/wav"}}
    base = "/api/voice"
    assert client.get(base + "/capabilities").json()["transcribe"] == ["en-US"]
    unsupported = client.post(base + "/transcribe?language=ur-PK", **audio)
    assert unsupported.status_code == 422
    assert unsupported.json()["detail"] == "The selected language is unavailable for this operation"
    assert client.post(base + "/transcribe?language=en-US&wake_word=Atlas", **audio).json() == {
        "text": "", "speech_detected": True, "wake_word_matched": False,
    }
    transcript = client.post(base + "/transcribe?language=en-US&wake_word=indus", **audio).json()
    assert transcript == {"text": "Hey Indus, take a note", "speech_detected": True, "wake_word_matched": True}
    result = client.post(base + "/synthesize", json={"text": "Hello", "language": "en-US"})
    assert result.content == wav()
    assert result.headers["content-type"] == "audio/wav"
    unsupported_speech = client.post(base + "/synthesize", json={"text": "Hello", "language": "ur-PK"})
    assert unsupported_speech.status_code == 422
    assert unsupported_speech.json()["detail"] == "The selected language is unavailable for this operation"
    reopened = TestClient(create_app(tmp_path, voice_factory=lambda: None), **options)
    assert reopened.get(base + "/capabilities").json()["transcribe"] == []
    assert [row["content"] for row in reopened.get(base + "/history").json()] == ["Hello", transcript["text"]]
    assert reopened.delete(base + "/history").status_code == 204
    assert reopened.get(base + "/history").json() == []


def test_voice_validation_and_silence(tmp_path):
    client = TestClient(create_app(tmp_path, voice_factory=SpeechFixture), base_url="http://127.0.0.1:8765")
    url = "/api/voice/transcribe?language=en-US"
    headers = {"Content-Type": "audio/wav"}
    assert client.post(url, content=wav()).status_code == 415
    assert client.post(url, content=b"invalid", headers=headers).status_code == 422
    assert client.post(url, content=b"0" * (MAX_WAV + 1), headers=headers).status_code == 413
    assert client.post(url, content=wav(0), headers=headers).json()["speech_detected"] is False
    assert client.get("/api/voice/history").json() == []


def test_disconnected_voice_request_cancels_provider_operation():
    from fastapi import HTTPException

    class DisconnectedRequest:
        async def is_disconnected(self):
            return True

    cancelled = asyncio.Event()

    async def provider_operation():
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    async def run():
        with pytest.raises(HTTPException) as error:
            await while_connected(DisconnectedRequest(), provider_operation())
        assert error.value.status_code == 499
        assert cancelled.is_set()

    asyncio.run(run())


@pytest.mark.parametrize("audio_case", ["malformed", "oversized"])
def test_invalid_synthesized_audio_is_rejected_without_history(tmp_path, audio_case):
    class InvalidOutput(SpeechFixture):
        async def synthesize(self, text, language):
            return b"not a wave" if audio_case == "malformed" else b"0" * (MAX_WAV + 1)

    client = TestClient(create_app(tmp_path, voice_factory=InvalidOutput), base_url="http://127.0.0.1:8765")

    response = client.post("/api/voice/synthesize", json={"text": "Hello", "language": "en-US"})

    assert response.status_code == 503
    assert client.get("/api/voice/history").json() == []


@pytest.mark.skipif(sys.platform != "win32" or not os.getenv("INDUS_TEST_NATIVE_SPEECH"),
                    reason="Requires opt-in and installed Windows en-US voices/recognizer")
def test_installed_windows_english_provider():
    async def run():
        provider = WindowsSpeech()
        capabilities = await provider.capabilities()
        assert "en-US" in capabilities["synthesize"] and "en-US" in capabilities["transcribe"]
        audio = await provider.synthesize("Hello world", "en-US")
        assert contains_voice(audio)
        text = await provider.transcribe(audio, "en-US")
        assert text.strip(" .").lower() == "hello world"

    asyncio.run(run())
