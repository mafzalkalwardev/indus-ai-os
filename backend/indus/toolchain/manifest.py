"""Toolchain manifest schema and curated portable tool records.

Provisioning downloads are gated: records describe artifacts and verification
without fetching large toolchains until the owner authorizes them.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class ToolRecord:
    name: str
    version: str
    operating_systems: tuple[str, ...]
    architecture: tuple[str, ...]
    artifact_source: str
    license: str
    sha256: str | None
    install_location: str  # relative to INDUS portable root, may use {INDUS_ROOT}
    dependencies: tuple[str, ...] = ()
    health_command: tuple[str, ...] = ()
    health_contains: str | None = None
    compatibility: str = ""
    size_class: str = "small"  # small | medium | large — large needs authorization
    optional: bool = True

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ToolchainManifest:
    schema_version: int
    tools: tuple[ToolRecord, ...]
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "tools": [tool.to_dict() for tool in self.tools],
            "notes": list(self.notes),
        }


def default_manifest() -> ToolchainManifest:
    """Planning manifest. SHA-256 filled when artifacts are pinned after authorization."""
    tools = (
        ToolRecord(
            name="python",
            version="3.12.x",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="portable embeddable / official installer (owner-authorized)",
            license="PSF",
            sha256=None,
            install_location="{INDUS_ROOT}/toolchain/python",
            health_command=("{tool}", "--version"),
            health_contains="Python 3.12",
            compatibility="Required for INDUS runtime and autodev fixtures",
            size_class="medium",
            optional=False,
        ),
        ToolRecord(
            name="pip",
            version="bundled",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="ensurepip / wheelhouse",
            license="MIT",
            sha256=None,
            install_location="{INDUS_ROOT}/toolchain/python",
            dependencies=("python",),
            health_command=("{tool}", "--version"),
            health_contains="pip",
            size_class="small",
            optional=False,
        ),
        ToolRecord(
            name="nodejs",
            version="24.x LTS (pin after auth)",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="nodejs.org portable zip/tarball (owner-authorized)",
            license="MIT",
            sha256=None,
            install_location="{INDUS_ROOT}/toolchain/node",
            health_command=("{tool}", "--version"),
            health_contains="v",
            size_class="medium",
        ),
        ToolRecord(
            name="npm",
            version="bundled-with-node",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="nodejs distribution",
            license="Artistic-2.0",
            sha256=None,
            install_location="{INDUS_ROOT}/toolchain/node",
            dependencies=("nodejs",),
            health_command=("{tool}", "--version"),
            size_class="small",
        ),
        ToolRecord(
            name="git",
            version="portable",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="Git for Windows Portable / distro package mirror (authorized)",
            license="GPL-2.0",
            sha256=None,
            install_location="{INDUS_ROOT}/toolchain/git",
            health_command=("{tool}", "--version"),
            health_contains="git version",
            size_class="medium",
        ),
        ToolRecord(
            name="cmake",
            version="3.x",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="cmake.org binary (authorized)",
            license="BSD-3-Clause",
            sha256=None,
            install_location="{INDUS_ROOT}/toolchain/cmake",
            health_command=("{tool}", "--version"),
            health_contains="cmake version",
            size_class="medium",
        ),
        ToolRecord(
            name="gcc",
            version="host-or-portable",
            operating_systems=("Linux",),
            architecture=("x86_64",),
            artifact_source="portable mingw/llvm or host (discovery only)",
            license="GPL-3.0",
            sha256=None,
            install_location="{INDUS_ROOT}/toolchain/mingw64",
            health_command=("{tool}", "--version"),
            size_class="large",
        ),
        ToolRecord(
            name="msvc-build-tools",
            version="discovery-only",
            operating_systems=("Windows",),
            architecture=("AMD64",),
            artifact_source="host Visual Studio Build Tools (never auto-installed)",
            license="MS proprietary",
            sha256=None,
            install_location="host",
            health_command=(),
            compatibility="Detect only; do not install without authorization",
            size_class="large",
        ),
        ToolRecord(
            name="rustc",
            version="stable",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="rustup portable toolchain (authorized)",
            license="MIT OR Apache-2.0",
            sha256=None,
            install_location="{INDUS_ROOT}/toolchain/rust",
            health_command=("{tool}", "--version"),
            health_contains="rustc",
            size_class="large",
        ),
        ToolRecord(
            name="cargo",
            version="stable",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="rustup",
            license="MIT OR Apache-2.0",
            sha256=None,
            install_location="{INDUS_ROOT}/toolchain/rust",
            dependencies=("rustc",),
            health_command=("{tool}", "--version"),
            size_class="large",
        ),
        ToolRecord(
            name="ffmpeg",
            version="host-or-portable",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="trusted static build (authorized)",
            license="LGPL/GPL depending on build",
            sha256=None,
            install_location="{INDUS_ROOT}/toolchain/ffmpeg",
            health_command=("{tool}", "-version"),
            health_contains="ffmpeg version",
            size_class="medium",
        ),
        ToolRecord(
            name="llama-cpp-cpu",
            version="pinned-runtime",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="INDUS pinned CPU llama.cpp archive",
            license="MIT",
            sha256=None,
            install_location="{INDUS_ROOT}/runtime/llama-cpu",
            health_command=("{tool}", "--help"),
            size_class="medium",
            optional=False,
        ),
        ToolRecord(
            name="llama-cpp-cuda",
            version="pinned-runtime",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="INDUS pinned CUDA llama.cpp (authorized; Host B)",
            license="MIT",
            sha256=None,
            install_location="{INDUS_ROOT}/runtime/llama-cuda",
            health_command=("{tool}", "--help"),
            health_contains="gpu",
            compatibility="Requires NVIDIA driver + CUDA-capable GPU",
            size_class="large",
        ),
        ToolRecord(
            name="pytest",
            version="pinned-wheel",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="offline wheelhouse",
            license="MIT",
            sha256=None,
            install_location="{INDUS_ROOT}/.venv",
            dependencies=("python", "pip"),
            health_command=("{tool}", "--version"),
            health_contains="pytest",
            size_class="small",
            optional=False,
        ),
        ToolRecord(
            name="docs-offline",
            version="bundled",
            operating_systems=("Windows", "Linux"),
            architecture=("any",),
            artifact_source="docs/ tree in portable package",
            license="Project",
            sha256=None,
            install_location="{INDUS_ROOT}/docs",
            health_command=(),
            size_class="small",
            optional=False,
        ),
        ToolRecord(
            name="wheelhouse",
            version="pinned",
            operating_systems=("Windows", "Linux"),
            architecture=("x86_64", "AMD64"),
            artifact_source="launchers/offline_runtime.py prepared cache",
            license="mixed (pinned deps)",
            sha256=None,
            install_location="{INDUS_ROOT}/wheelhouse",
            dependencies=("python", "pip"),
            size_class="medium",
            optional=False,
        ),
    )
    return ToolchainManifest(
        schema_version=1,
        tools=tools,
        notes=(
            "Large toolchains require separate owner authorization before download.",
            "Prefer portable paths under {INDUS_ROOT}; fall back to host discovery.",
            "Drive letters and mount points must resolve via relocatable INDUS_ROOT.",
        ),
    )
