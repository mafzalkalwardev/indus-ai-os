"""Hardware-aware voice/vision provider plan — fixture/research only."""

from __future__ import annotations

from dataclasses import asdict, dataclass


LANGUAGE_PRIORITIES = ("en", "ur", "sd", "hi", "pa", "ar")


@dataclass
class ProviderCandidate:
    name: str
    capability: str  # stt|tts|vad|ocr|vision|lid
    languages: tuple[str, ...]
    size_class: str
    license: str
    notes: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class VoiceVisionPlan:
    languages: tuple[str, ...]
    providers: list[ProviderCandidate]
    evaluation_datasets: list[str]
    download_authorized: bool = False

    def to_dict(self) -> dict:
        return {
            "languages": list(self.languages),
            "providers": [item.to_dict() for item in self.providers],
            "evaluation_datasets": self.evaluation_datasets,
            "download_authorized": self.download_authorized,
        }


def default_plan() -> VoiceVisionPlan:
    return VoiceVisionPlan(
        languages=LANGUAGE_PRIORITIES,
        providers=[
            ProviderCandidate("windows-sapi", "tts", ("en",), "host", "OS", "Existing INDUS provider"),
            ProviderCandidate("windows-sapi", "stt", ("en",), "host", "OS", "en-US verified historically"),
            ProviderCandidate("whisper.cpp-tiny", "stt", ("en", "hi", "ar"), "medium", "MIT", "Download requires approval"),
            ProviderCandidate("piper", "tts", ("en", "ar", "hi"), "medium", "MIT", "Urdu/Sindhi scarce"),
            ProviderCandidate("tesseract/windows-ocr", "ocr", ("en",), "host", "Apache-2.0/OS", "Existing media path"),
            ProviderCandidate("langid/fasttext-lid", "lid", LANGUAGE_PRIORITIES, "small", "BSD/CC", "Short utterance limits"),
        ],
        evaluation_datasets=[
            "fixtures/voice/en_synthetic.jsonl",
            "fixtures/voice/ur_synthetic.jsonl",
            "fixtures/voice/sd_synthetic.jsonl",
        ],
        download_authorized=False,
    )
