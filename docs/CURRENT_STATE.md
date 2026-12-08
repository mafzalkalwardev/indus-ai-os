# Current state

T01 complete on branch `codex/portable-foundation`. Next task is T02 hardware detection.

- Host baseline: Windows 11 Pro, Intel Core i7-1165G7, Iris Xe, 8 GB installed RAM, roughly 460 MiB available initially and 1.60 GiB on recheck. D: had 26.85 GiB free and C: about 4.64 GiB. Python 3.12.10, Git 2.55.0.windows.5, Node 24.19.0 and npm 11.17.0 were observed.
- Files: `backend/indus/`, `pyproject.toml`, pinned requirements, `tests/test_foundation.py`, Python CI workflow, README and checkpoint docs.
- Windows evidence: `python -m venv .venv`; `.venv/Scripts/python -m pip install -r requirements-dev.txt -e .`; `.venv/Scripts/python -m pytest -q` (11 passed); `.venv/Scripts/python -m pip check` (clean). A live `indus --home` smoke from a different directory with a space in the home name returned HTTP 200 and the expected JSON on loopback. Branding diff and whitespace checks passed.
- GitHub Actions and Linux have no execution evidence at this checkpoint. No model or boot media has been installed.
