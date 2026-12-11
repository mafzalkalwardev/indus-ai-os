"""Trusted local model inventory and conservative CPU memory estimates."""

import ipaddress
from pathlib import Path
import stat
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DownloadSource(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    url: str = Field(min_length=1, max_length=2048)
    size_bytes: int = Field(ge=4, le=16 * 1024**3)
    redirect_hosts: list[str] = Field(default_factory=list, max_length=8)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._-]+$")
    artifact: str = Field(min_length=1)
    endpoint: str
    context_tokens: int = Field(ge=2, le=1_048_576)
    kv_bytes_per_token: int = Field(gt=0)
    runtime_overhead_bytes: int = Field(ge=256 * 1024**2)
    chat_template: Literal["plain", "qwen2.5", "llama2", "llama3"] = "plain"
    license: str | None = Field(default=None, max_length=100)
    provenance: str | None = Field(default=None, max_length=2048)
    sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    backend_key_env: str | None = Field(default=None, pattern=r"^INDUS_LLAMA_[A-Z0-9_]{1,80}$")
    download: DownloadSource | None = None

    @field_validator("endpoint")
    @classmethod
    def loopback_only(cls, value: str) -> str:
        address = urlsplit(value)
        if (
            address.scheme != "http"
            or address.hostname is None
            or not ipaddress.ip_address(address.hostname).is_loopback
            or address.username is not None
            or address.port is None
            or address.port == 0
            or address.path not in ("", "/")
            or address.query
            or address.fragment
        ):
            raise ValueError("expected an HTTP loopback IP and explicit port")
        return f"http://{address.netloc}"

    def estimated_ram(self, path: Path) -> int:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or path.suffix.lower() != ".gguf":
            raise ValueError("model artifact must be a regular GGUF file")
        with path.open("rb") as artifact:
            if artifact.read(4) != b"GGUF":
                raise ValueError("model artifact has no GGUF signature")
        return (
            info.st_size + self.context_tokens * self.kv_bytes_per_token + self.runtime_overhead_bytes
        )


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    models: list[Model] = Field(max_length=32)

    @field_validator("models")
    @classmethod
    def unique_models(cls, models: list[Model]) -> list[Model]:
        if len(models) != len({model.id for model in models}):
            raise ValueError("model IDs must be unique")
        return models


def load_manifest(home: Path) -> Manifest:
    path = home / "config" / "models.json"
    try:
        return Manifest.model_validate_json(path.read_bytes())
    except FileNotFoundError:
        return Manifest(models=[])
    except (OSError, ValueError) as error:
        raise ValueError(f"Invalid model manifest {path}") from error
