"""Runtime configuration anchored to the checkout or an explicit portable home."""

import ipaddress
import json
import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RuntimeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    bind: str = "127.0.0.1"
    port: int = Field(default=8765, ge=1, le=65535)
    data_root: str = Field(default="runtime-data", min_length=1)
    network_tools_enabled: bool = False
    external_publish_enabled: bool = False
    self_update_auto_activate: bool = False
    max_task_retries: int = Field(default=2, ge=0)
    voice_microphone_default: bool = False

    @field_validator("bind")
    @classmethod
    def require_loopback(cls, value: str) -> str:
        if not ipaddress.ip_address(value).is_loopback:
            raise ValueError("bind must be a loopback IP address")
        return value

    def data_path(self, home: Path) -> Path:
        return (home / self.data_root).resolve()


def resolve_home(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return explicit.expanduser().resolve()
    if value := os.environ.get("INDUS_HOME"):
        return Path(value).expanduser().resolve()
    checkout = Path(__file__).resolve().parents[2]
    if (checkout / "config" / "runtime-defaults.json").is_file():
        return checkout
    raise ValueError("Set INDUS_HOME or pass --home to select a portable home")


def load_config(home: Path) -> RuntimeConfig:
    path = home / "config" / "runtime-defaults.json"
    try:
        contents = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return RuntimeConfig()
    except OSError as error:
        raise ValueError(f"Cannot read runtime config {path}: {error.strerror}") from error
    try:
        return RuntimeConfig.model_validate(json.loads(contents))
    except ValueError as error:
        raise ValueError(f"Invalid runtime config {path}") from error
