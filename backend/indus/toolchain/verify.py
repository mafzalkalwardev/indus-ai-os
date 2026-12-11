"""Health verification for discovered toolchain executables."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import subprocess

from indus.toolchain.manifest import ToolRecord


@dataclass
class VerificationResult:
    ok: bool
    ran: bool
    command: list[str]
    output: str
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def verify_tool(record: ToolRecord, executable: Path, *, timeout: float = 5.0) -> VerificationResult:
    if not record.health_command:
        return VerificationResult(True, False, [], "", None)
    command = [part.replace("{tool}", str(executable)) for part in record.health_command]
    # Special-case pip via python -m pip when executable is the interpreter.
    if record.name == "pip" and executable.name.lower().startswith("python"):
        command = [str(executable), "-m", "pip", "--version"]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return VerificationResult(False, True, command, "", str(error))
    output = (completed.stdout or "") + (completed.stderr or "")
    ok = completed.returncode == 0
    if ok and record.health_contains and record.health_contains.lower() not in output.lower():
        # llama CUDA help may return 0/1; treat contains miss as soft failure.
        ok = False
    return VerificationResult(ok, True, command, output[:4000], None if ok else "unexpected health output")
