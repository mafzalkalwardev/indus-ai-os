"""Fixture and live-model coding agents for the autonomous loop."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class FixtureCodingAgent:
    """Deterministic agent for offline verification. Not Level-1 acceptance."""

    live = False

    def __init__(self, edits: dict[str, str], plan: dict[str, Any] | None = None, fail_once: bool = False):
        self.edits = edits
        self.plan = plan
        self.fail_once = fail_once
        self._attempts = 0

    def generate_plan(self, objective: str, context: str) -> str:
        plan = self.plan or {
            "objective": objective,
            "steps": [
                {"id": "1", "action": "apply_patch", "target": "", "detail": "Implement"},
                {"id": "2", "action": "run_tests", "target": "", "detail": "Verify"},
            ],
            "files_to_touch": list(self.edits),
            "tests_to_run": ["tests"],
            "success_criteria": ["tests pass"],
        }
        return json.dumps(plan)

    def generate_patch(self, objective: str, context: str, feedback: str | None = None) -> str:
        self._attempts += 1
        if self.fail_once and self._attempts == 1:
            # Intentionally broken first attempt to exercise diagnose/repair.
            broken = {path: "def broken():\n    return None\n" for path in self.edits}
            return json.dumps({"summary": "broken attempt", "edits": broken})
        return json.dumps({"summary": objective[:80], "edits": self.edits})


class OpenAICompatibleCodingAgent:
    """Opt-in live agent against a local OpenAI-compatible endpoint."""

    live = True

    def __init__(self, base_url: str, model: str, timeout: float = 120.0):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def _chat_url(self) -> str:
        base = self.base_url.rstrip("/")
        if base.endswith("/v1"):
            return f"{base}/chat/completions"
        return f"{base}/v1/chat/completions"

    def _complete(self, prompt: str, max_tokens: int = 1024) -> str:
        payload = json.dumps(
            {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "max_tokens": max_tokens,
            }
        ).encode("utf-8")
        request = Request(
            self._chat_url(),
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (URLError, HTTPError, TimeoutError, ValueError) as error:
            raise RuntimeError(f"Live model request failed: {error}") from error
        return body["choices"][0]["message"]["content"]

    def generate_plan(self, objective: str, context: str) -> str:
        prompt = (
            "Return ONLY JSON for a development plan with keys objective, steps "
            "(id,action,target,detail), files_to_touch, tests_to_run, success_criteria. "
            "Allowed actions: inspect_repo, retrieve_context, generate_plan, validate_plan, "
            "create_workspace, write_file, apply_patch, run_tests, read_test_output, diagnose, "
            "revise, review_diff, git_commit, save_evidence, request_approval, cancel.\n"
            f"Objective: {objective}\nContext:\n{context}"
        )
        return self._complete(prompt)

    def generate_patch(self, objective: str, context: str, feedback: str | None = None) -> str:
        prompt = (
            "Return ONLY JSON with keys summary and edits (path -> full new file contents). "
            "Do not include markdown fences.\n"
            f"Objective: {objective}\nContext:\n{context}\n"
        )
        if feedback:
            prompt += f"\nFeedback:\n{feedback}"
        return self._complete(prompt, max_tokens=2048)


def load_fixture_edits(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8"))
