"""Structured development plan schema and validation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class PlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=40)
    action: str = Field(min_length=1, max_length=40)
    target: str = Field(default="", max_length=240)
    detail: str = Field(default="", max_length=1000)


class DevelopmentPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    objective: str = Field(min_length=1, max_length=2000)
    steps: list[PlanStep] = Field(min_length=1, max_length=24)
    files_to_touch: list[str] = Field(default_factory=list, max_length=24)
    tests_to_run: list[str] = Field(default_factory=list, max_length=16)
    success_criteria: list[str] = Field(min_length=1, max_length=16)


@dataclass
class PlanValidation:
    ok: bool
    plan: dict | None
    errors: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def parse_plan_json(text: str) -> PlanValidation:
    try:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end < 0:
            return PlanValidation(False, None, ["No JSON object found"])
        data = json.loads(text[start : end + 1])
        plan = DevelopmentPlan.model_validate(data)
        return PlanValidation(True, plan.model_dump(), [])
    except (ValueError, ValidationError) as error:
        return PlanValidation(False, None, [str(error)])


def validate_plan_against_permissions(plan: dict[str, Any], allowed_actions: set[str]) -> PlanValidation:
    parsed = DevelopmentPlan.model_validate(plan)
    errors = []
    for step in parsed.steps:
        if step.action not in allowed_actions:
            errors.append(f"Unauthorized plan action: {step.action}")
    if errors:
        return PlanValidation(False, None, errors)
    return PlanValidation(True, parsed.model_dump(), [])
