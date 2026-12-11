"""Portable SSD deployment helpers (no automatic downloads)."""

from indus.deploy.layout import SSD_LAYOUT, build_ssd_skeleton, resolve_indus_root
from indus.deploy.guards import assert_live_agent, production_fixture_forbidden
from indus.deploy.diagnostics import run_deployment_diagnostics

__all__ = [
    "SSD_LAYOUT",
    "assert_live_agent",
    "build_ssd_skeleton",
    "production_fixture_forbidden",
    "resolve_indus_root",
    "run_deployment_diagnostics",
]
