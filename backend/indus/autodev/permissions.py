"""Permission boundaries for autonomous development. Models cannot expand these."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


ALLOWED_ACTIONS = frozenset({
    "inspect_repo",
    "retrieve_context",
    "generate_plan",
    "validate_plan",
    "create_workspace",
    "write_file",
    "apply_patch",
    "run_tests",
    "read_test_output",
    "diagnose",
    "revise",
    "review_diff",
    "git_commit",
    "save_evidence",
    "request_approval",
    "cancel",
})


@dataclass(frozen=True)
class PermissionSet:
    actions: frozenset[str] = field(default_factory=lambda: frozenset({
        "inspect_repo",
        "retrieve_context",
        "generate_plan",
        "validate_plan",
        "create_workspace",
        "write_file",
        "apply_patch",
        "run_tests",
        "read_test_output",
        "diagnose",
        "revise",
        "review_diff",
        "git_commit",
        "save_evidence",
        "request_approval",
        "cancel",
    }))
    max_retries: int = 3
    test_timeout_seconds: float = 30.0
    max_files_touched: int = 12
    allow_network: bool = False
    allow_shell: bool = False  # unrestricted shell never permitted
    protected_paths: tuple[str, ...] = (
        "backend/indus/owner_access.py",
        "backend/indus/vault.py",
        "backend/indus/tool_broker.py",
        "backend/indus/maintenance.py",
        "launchers/",
    )

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["actions"] = sorted(self.actions)
        return payload


def validate_actions(requested: list[str], permissions: PermissionSet) -> list[str]:
    """Return only actions already granted. Model requests cannot add new ones."""
    allowed = []
    for action in requested:
        if action in permissions.actions and action in ALLOWED_ACTIONS:
            allowed.append(action)
    return allowed


def is_protected(path: str, permissions: PermissionSet) -> bool:
    normalized = path.replace("\\", "/")
    for protected in permissions.protected_paths:
        if normalized == protected or normalized.startswith(protected):
            return True
    return False
