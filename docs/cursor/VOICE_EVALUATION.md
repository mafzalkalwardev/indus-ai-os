# Multilingual Voice Evaluation (C001)

**Existing implementation:** `backend/indus/voice.py` — Windows SAPI via PowerShell; en-US verified on host historically.  
**Physical microphone / non-English quality:** **not** verified in C001.  
**Large speech models:** **not** downloaded.

## Current architecture

- `SpeechProvider` protocol: `capabilities`, `transcribe`, `synthesize`
- Optional `SpeakerProvider` (diarization without auth authority)
- WAV bounds (30 s mono PCM16 16 kHz)
- Locale validation rejects unavailable languages with HTTP 422
- Wake-word path exists against captured audio (Windows)

## Lightweight offline candidates (research — not installed)

| Capability | Candidate | Languages of interest | Approx size | License (typical) | Limitations |
| --- | --- | --- | --- | --- | --- |
| STT | faster-whisper / whisper.cpp tiny–small | en strong; ur/hi/ar partial; sd/pa weak | ~75–500 MB | MIT (code); model terms vary | Urdu/Sindhi/Punjabi quality unproven without eval sets |
| STT | Vosk small models | en, hi, limited others | ~40–100 MB | Apache-2.0 | Sindhi/Punjabi coverage sparse |
| TTS | Piper | en, ar, hi (community) | ~15–60 MB / voice | MIT | Urdu/Sindhi/Punjabi voices scarce |
| TTS | eSpeak-NG | Many incl. hi/ur approximations | <10 MB | GPL-3.0 | Robotic; not natural Urdu/Sindhi |
| LID | langid.py / fastText LID | 100+ langs | <1–200 MB | BSD / CC | Short utterances unreliable |
| Wake word | openWakeWord / Porcupine | mostly en | small | Apache / proprietary options | Non-English wake phrases limited |

### Language expectations (planning only)

| Language | STT outlook | TTS outlook | Notes |
| --- | --- | --- | --- |
| English | Good with tiny/base Whisper or SAPI | Good | Already partially covered by SAPI |
| Urdu | Fair with multilingual Whisper; needs eval | Weak offline natural voices | Nastaliq orthography; code-switching |
| Sindhi | Poor–fair; scarce models | Poor | Likely needs fine-tune / community data |
| Hindi | Fair–good | Fair (Piper community) | Devanagari |
| Punjabi | Fair (Gurmukhi better than Shahmukhi in OSS) | Weak | Dual scripts |
| Arabic | Fair–good | Fair | Dialect variance |

## Modular provider proposal

1. Keep `SpeechProvider` protocol unchanged.
2. Add optional providers under a future `backend/indus/voice_providers/` (not shipped in C001 binaries):
   - `WindowsSapiProvider` (existing)
   - `WhisperCppProvider` (subprocess, bounded WAV)
   - `PiperProvider` (subprocess)
   - `LanguageIdProvider` (pre-route)
3. Capability API already lists locales; dashboard should show unavailable locales explicitly (see dashboard review).
4. Fixture tests: inject fake provider returning fixed transcripts; locale 422 already covered in main suite.

## C001 fixture stance

No speech model download. No mic claim. Document-only + protocol-preserving recommendation for Codex integration after owner authorization to fetch models.
