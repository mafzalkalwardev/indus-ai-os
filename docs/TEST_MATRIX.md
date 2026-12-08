# Release acceptance matrix
| Gate | Evidence at the beta checkpoint |
| --- | --- |
| Windows packaged launch and dashboard assets | Pass on local Windows 11 AMD64 with Python 3.12.10. `python scripts/verify_release.py dist/verified/indus-ai-os-0.1.0rc3-beta.zip`. |
| Linux launcher and hardware probes | Pass on hosted Ubuntu, including relocated home, shutdown and RC3 package startup/restore. Run 47980212574 reproduced the Windows archive digest. |
| Portable directory and single writer | Pass on local Windows and hosted Ubuntu for paths containing spaces and separate homes sharing a storage root. Physical drive-letter relocation remains untested. |
| Chat, fallback, low RAM, model selection and restart | Stories260K passed real Windows CPU streaming, cancellation, backend failure, reserve checks and native SQLite persistence through the dashboard API. Fallback and Qwen chat formatting also passed fixtures. Live Qwen and a live-model browser run remain pending. |
| Scheduler resume, idempotency and approval | Pass on native and hosted Python suites. Only local workflows execute. |
| Project isolation and citations | Pass with real SQLite and Windows Edge. External research fetch and embedding providers used fixtures. |
| Tool permission denial, timeout and stop | Pass with registered commands and a Windows Edge loopback browser fixture. General desktop input and full-display screenshots are outstanding. |
| Native voice | en-US TTS and STT passed on Windows with SAPI and virtual microphone input. Physical capture, Urdu, Sindhi, Hindi, Linux providers and speaker identification are unverified. |
| Creative processing | Windows FFmpeg 9.0.2 image, audio and video fixtures passed. Local TXT/DOCX extraction and native Windows en-US OCR passed. Real vision and generative models are unverified. |
| Integration providers | Gmail, Calendar, Mastodon, HubSpot and GitHub used transport fixtures. No live business actions. |
| Plugin validation and release rollback | Pass for declarative plugin operations, altered archive rejection, capability escalation denial and rollback. |
| Shutdown, backup and restore | Pass for the packaged Windows and Ubuntu beta. SQLite snapshot integrity verified and restored data served by a restarted process. |
| UI keyboard and responsive smoke | Pass in Windows Edge for the skip link, navigation, conversation flows, citation retrieval, studio text extraction and a 390 px viewport. Full accessibility audit and other browsers remain pending. |
| Release package and checksums | Windows and hosted Ubuntu produced the same RC3 ZIP SHA-256. Manifest hashes, packaged startup and dashboard assets passed. |
| Physical boot, Secure Boot and external storage | Not run. Build a Debian image in an authorized isolated environment, then run VM and physical checks separately. No host disks or bootloaders were modified. |
| Authenticated owner UI and encrypted vault | Pending. Runtime is loopback-only with OS-user-local trust. |

Windows extended regression used `INDUS_TEST_NATIVE_SPEECH=1`, `INDUS_TEST_TOOL_BROWSER=1`, `INDUS_TEST_FFMPEG=1` and `INDUS_TEST_WINDOWS_OCR=1` with `python -m pytest -q`. Hosted tests skip platform-specific opt-ins unless the executable is present. Use `npm run smoke` in `frontend/` for the browser smoke. Use compatible installed Edge/Chromium, Windows speech/OCR engines and FFmpeg for the optional tests.
