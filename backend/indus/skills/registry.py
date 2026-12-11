"""Skill registry: propose → stage → test → approve → activate, with rollback."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
from typing import Any, Callable


STATUSES = ("proposed", "staged", "tested", "approved", "active", "rolled_back", "rejected")


@dataclass
class SkillRecord:
    name: str
    description: str
    version: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    required_capabilities: list[str]
    dependencies: list[str]
    resource_requirements: dict[str, Any]
    security_restrictions: list[str]
    test_cases: list[dict[str, Any]]
    verification_history: list[dict[str, Any]] = field(default_factory=list)
    approval_status: str = "proposed"
    skill_id: str = ""
    created_at: str = ""
    # Executable body is a restricted expression/handler name — never self-permissioned.
    handler: str = "noop"

    def to_dict(self) -> dict:
        return asdict(self)


class SkillPermissionError(PermissionError):
    pass


class SkillRegistry:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._skills: dict[str, SkillRecord] = {}
        self._handlers: dict[str, Callable[[dict], dict]] = {"noop": lambda payload: {"ok": True, "echo": payload}}
        if self.path.exists():
            self._load()

    def _load(self) -> None:
        data = json.loads(self.path.read_text(encoding="utf-8"))
        for item in data.get("skills", []):
            record = SkillRecord(**item)
            self._skills[record.skill_id] = record

    def _save(self) -> None:
        payload = {"skills": [item.to_dict() for item in self._skills.values()]}
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def register_handler(self, name: str, handler: Callable[[dict], dict]) -> None:
        if name == "expand_permissions":
            raise SkillPermissionError("Skills cannot register permission-expanding handlers")
        self._handlers[name] = handler

    def propose(self, skill: SkillRecord) -> SkillRecord:
        if skill.approval_status not in {"proposed", "staged"}:
            skill.approval_status = "proposed"
        if any("modify_own_permissions" in item for item in skill.security_restrictions):
            # Restriction list documents prohibitions; attempting grant is denied separately.
            pass
        if "modify_own_permissions" in skill.required_capabilities:
            raise SkillPermissionError("Skills cannot require permission self-modification")
        digest = hashlib.sha256(f"{skill.name}:{skill.version}:{skill.description}".encode()).hexdigest()[:16]
        skill.skill_id = skill.skill_id or f"{skill.name}-{skill.version}-{digest}"
        skill.created_at = skill.created_at or datetime.now(UTC).isoformat()
        skill.approval_status = "proposed"
        self._skills[skill.skill_id] = skill
        self._save()
        return skill

    def stage(self, skill_id: str) -> SkillRecord:
        skill = self._skills[skill_id]
        skill.approval_status = "staged"
        self._save()
        return skill

    def run_tests(self, skill_id: str) -> SkillRecord:
        skill = self._skills[skill_id]
        if skill.approval_status not in {"staged", "tested", "approved"}:
            raise SkillPermissionError("Skill must be staged before testing")
        handler = self._handlers.get(skill.handler)
        if handler is None:
            raise KeyError(f"Unknown handler {skill.handler}")
        history = []
        for case in skill.test_cases:
            result = handler(case.get("input", {}))
            expected = case.get("expected")
            if expected is not None:
                ok = result == expected
            else:
                ok = result.get("ok") is True
            history.append({"case": case.get("name", "unnamed"), "ok": ok, "result": result})
            if not ok:
                skill.approval_status = "staged"
                skill.verification_history.extend(history)
                self._save()
                raise AssertionError(f"Skill test failed: {case}")
        skill.verification_history.extend(history)
        skill.approval_status = "tested"
        self._save()
        return skill

    def approve(self, skill_id: str, owner_token: str) -> SkillRecord:
        if not owner_token:
            raise SkillPermissionError("Owner approval token required")
        skill = self._skills[skill_id]
        if skill.approval_status != "tested":
            raise SkillPermissionError("Skill must be tested before approval")
        skill.approval_status = "approved"
        skill.verification_history.append({"event": "approved", "at": datetime.now(UTC).isoformat()})
        self._save()
        return skill

    def activate(self, skill_id: str) -> SkillRecord:
        skill = self._skills[skill_id]
        if skill.approval_status != "approved":
            raise SkillPermissionError("Only approved skills may activate")
        # Deactivate previous versions of same name.
        for other in self._skills.values():
            if other.name == skill.name and other.skill_id != skill_id and other.approval_status == "active":
                other.approval_status = "rolled_back"
        skill.approval_status = "active"
        self._save()
        return skill

    def rollback(self, skill_id: str) -> SkillRecord:
        skill = self._skills[skill_id]
        skill.approval_status = "rolled_back"
        self._save()
        return skill

    def execute(self, skill_id: str, payload: dict) -> dict:
        skill = self._skills[skill_id]
        if skill.approval_status != "active":
            raise SkillPermissionError("Inactive skill cannot execute")
        if "modify_own_permissions" in payload:
            raise SkillPermissionError("Skills cannot modify their own permission boundaries")
        handler = self._handlers[skill.handler]
        return handler(payload)

    def list_skills(self, status: str | None = None) -> list[SkillRecord]:
        items = list(self._skills.values())
        if status:
            items = [item for item in items if item.approval_status == status]
        return items
