"""Module health checks and dependency mapping for Cursor packages."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from importlib import import_module
from typing import Any

from indus.integration.contracts import CURSOR_MODULES, ModuleContract


@dataclass
class ModuleHealth:
    name: str
    import_ok: bool
    missing_api: list[str] = field(default_factory=list)
    error: str | None = None
    integration_status: str = "unknown"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class HealthReport:
    ok: bool
    modules: list[ModuleHealth]
    dependency_graph: dict[str, list[str]]
    blockers: list[str]

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "modules": [item.to_dict() for item in self.modules],
            "dependency_graph": self.dependency_graph,
            "blockers": self.blockers,
        }


def _check_module(contract: ModuleContract) -> ModuleHealth:
    try:
        module = import_module(contract.package)
    except Exception as error:  # noqa: BLE001
        return ModuleHealth(contract.name, False, list(contract.public_api), str(error), contract.integration_status)
    missing = [name for name in contract.public_api if not hasattr(module, name)]
    return ModuleHealth(contract.name, True, missing, None if not missing else "missing public API", contract.integration_status)


def check_cursor_modules(contracts: tuple[ModuleContract, ...] = CURSOR_MODULES) -> HealthReport:
    modules = [_check_module(item) for item in contracts]
    graph = {item.name: list(item.depends_on) for item in contracts}
    blockers = []
    for item in modules:
        if not item.import_ok:
            blockers.append(f"{item.name}: import failed ({item.error})")
        elif item.missing_api:
            blockers.append(f"{item.name}: missing {item.missing_api}")
        if item.integration_status in {"wire_pending", "blocked"}:
            blockers.append(f"{item.name}: status={item.integration_status}")
    return HealthReport(ok=not any(not m.import_ok or m.missing_api for m in modules), modules=modules, dependency_graph=graph, blockers=blockers)


def unified_log(event: str, **fields: Any) -> dict:
    """Minimal structured log payload for Cursor modules (stdlib logging compatible)."""
    payload = {"component": "cursor-integration", "event": event, **fields}
    return payload
