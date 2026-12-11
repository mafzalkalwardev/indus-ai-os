"""Trust tiers for permanent knowledge. Never grants execution permissions."""

from __future__ import annotations

TRUSTED = "trusted"  # owner-approved objectives / charter
RESEARCH = "research"  # imported research — untrusted for permissions
HARDWARE = "hardware"
HISTORY = "history"
PROJECT = "project"
EXPERIENCE = "experience"
SKILL = "skill"

ALL_TIERS = frozenset({TRUSTED, RESEARCH, HARDWARE, HISTORY, PROJECT, EXPERIENCE, SKILL})

# Tiers that may influence goal selection (still never expand tool permissions).
GOAL_INFLUENCE = frozenset({TRUSTED, HARDWARE, HISTORY, EXPERIENCE})
