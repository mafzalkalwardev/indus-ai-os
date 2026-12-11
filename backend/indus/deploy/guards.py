"""Production guards against simulated intelligence on live paths."""

from __future__ import annotations

from typing import Any

from indus.autodev.agents import FixtureCodingAgent


class ProductionGuardError(RuntimeError):
    pass


def production_fixture_forbidden(*, allow_fixture: bool, agent: Any) -> None:
    if allow_fixture:
        return
    if isinstance(agent, FixtureCodingAgent) or getattr(agent, "live", True) is False:
        raise ProductionGuardError(
            "Production engineering path rejects fixture/simulated agents. "
            "Configure a local inference endpoint."
        )


def assert_live_agent(agent: Any) -> None:
    if not getattr(agent, "live", False):
        raise ProductionGuardError("Agent is not marked live=True")
    if isinstance(agent, FixtureCodingAgent):
        raise ProductionGuardError("FixtureCodingAgent cannot be used for live acceptance")
