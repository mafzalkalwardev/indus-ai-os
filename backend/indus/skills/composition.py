"""Skill matching and composition with protected-boundary checks (C009)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from indus.skills.registry import SkillPermissionError, SkillRecord, SkillRegistry

PROTECTED_CAPABILITIES = frozenset({
    "modify_own_permissions",
    "vault_access",
    "updater_control",
    "recovery_control",
    "authentication_control",
})


@dataclass
class CompositionPlan:
    name: str
    skill_names: list[str]
    steps: list[dict[str, Any]]
    blocked: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _by_name(registry: SkillRegistry, name: str) -> SkillRecord | None:
    matches = [item for item in registry.list_skills() if item.name == name]
    if not matches:
        return None
    active = [item for item in matches if item.approval_status == "active"]
    return (active or matches)[0]


def match_skills(registry: SkillRegistry, query: str, *, limit: int = 5) -> list[SkillRecord]:
    tokens = {token.casefold() for token in query.split() if len(token) > 2}
    scored: list[tuple[float, SkillRecord]] = []
    for skill in registry.list_skills():
        if skill.approval_status in {"rejected", "rolled_back"}:
            continue
        hay = f"{skill.name} {skill.description}".casefold()
        overlap = sum(1 for token in tokens if token in hay)
        if overlap:
            scored.append((float(overlap), skill))
    scored.sort(key=lambda item: (-item[0], item[1].name))
    return [item[1] for item in scored[:limit]]


def compose_skills(registry: SkillRegistry, skill_names: list[str], *, composition_name: str) -> CompositionPlan:
    steps: list[dict[str, Any]] = []
    blocked: list[str] = []
    for name in skill_names:
        skill = _by_name(registry, name)
        if skill is None:
            blocked.append(f"missing:{name}")
            continue
        caps = set(skill.required_capabilities)
        if caps & PROTECTED_CAPABILITIES:
            blocked.append(f"protected:{name}:{sorted(caps & PROTECTED_CAPABILITIES)}")
            continue
        steps.append({"skill": name, "handler": skill.handler, "version": skill.version})
    if blocked and not steps:
        raise SkillPermissionError(f"Composition blocked: {blocked}")
    return CompositionPlan(composition_name, skill_names, steps, blocked)



def propose_from_experience(
    registry: SkillRegistry,
    *,
    name: str,
    description: str,
    handler: str,
    test_cases: list[dict[str, Any]],
) -> SkillRecord:
    """Stage a reusable skill from a verified task. Activation still requires approval."""
    record = SkillRecord(
        name=name,
        description=description,
        version="0.1.0",
        input_schema={"type": "object"},
        output_schema={"type": "object"},
        required_capabilities=[],
        dependencies=[],
        resource_requirements={},
        security_restrictions=["no_protected_boundary"],
        test_cases=test_cases,
        handler=handler,
    )
    return registry.propose(record)
