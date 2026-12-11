"""Logical roles over a shared, sequential, read-only capability registry."""

from dataclasses import dataclass
from typing import Literal

Capability = Literal["hardware", "memory", "summarize", "review"]
RoleId = Literal["manager", "developer", "researcher", "tester", "security-reviewer",
                 "operator", "analyst", "designer", "media-specialist", "business-assistant",
                 "secretary", "memory-manager"]

EVIDENCE = {
    "hardware": "available_ram_bytes",
    "memory": "recent_conversations",
    "summarize": "evidence_inventory",
    "review": "reviewed_dependencies",
}
HANDOFF = {"summarize", "review"}


@dataclass(frozen=True)
class Role:
    name: str
    tools: tuple[Capability, ...]
    instruction: str
    expected_output: str
    timeout_seconds: int
    model_preference: str = "Shared local model for planning; deterministic execution"

    def public(self, identifier):
        return {
            "id": identifier, "name": self.name, "permitted_tools": self.tools,
            "instructions": self.instruction, "expected_output": self.expected_output,
            "model_preference": self.model_preference,
            "limits": {"timeout_seconds": self.timeout_seconds, "parallel": 1},
        }


ROLES: dict[RoleId, Role] = {
    "manager": Role("Manager", ("summarize",), "Assemble declared evidence for the owner.", "Evidence inventory", 5),
    "developer": Role("Developer", ("hardware",), "Report development host constraints.", "Host measurements", 15),
    "researcher": Role("Researcher", ("memory",), "Inventory available project conversation sources.", "Source metadata", 10),
    "tester": Role("Tester", ("review",), "Check the structure of delegated evidence.", "Dependency review", 5),
    "security-reviewer": Role("Security Reviewer", ("review",), "Review the evidence shape and its dependency boundaries.",
                              "Dependency review", 5),
    "operator": Role("Operator", ("hardware",), "Collect the current host resource measurements.", "Host measurements", 15),
    "analyst": Role("Analyst", ("summarize", "hardware"), "Inventory evidence or gather system measurements.",
                    "Evidence inventory or host measurements", 15),
    "designer": Role("Designer", ("summarize",), "Inventory inputs available for a design review.", "Evidence inventory", 5),
    "media-specialist": Role("Media Specialist", ("hardware",), "Report host constraints before any media work.",
                             "Host measurements", 15),
    "business-assistant": Role("Business Assistant", ("summarize",), "Inventory declared evidence for owner review.",
                               "Evidence inventory", 5),
    "secretary": Role("Secretary", ("memory",), "List scoped conversation titles and timestamps.", "Source metadata", 10),
    "memory-manager": Role("Memory Manager", ("memory",), "List conversation metadata within the project.",
                           "Source metadata", 10),
}

DEFAULT_ROLE: dict[Capability, RoleId] = {
    "hardware": "operator", "memory": "memory-manager", "summarize": "manager", "review": "tester",
}


def summarize(_, inputs):
    return {"evidence_inventory": {key: sorted(value) for key, value in inputs.items()}}


def review(_, inputs):
    if not inputs or any(not isinstance(value, dict) or not value for value in inputs.values()):
        raise ValueError("Declared evidence is missing or malformed")
    return {"reviewed_dependencies": sorted(inputs), "review": "structure checked"}
