param(
    [string]$HomePath,
    [ValidateSet('serve', 'prepare', 'backup', 'backup-encrypted', 'restore-encrypted', 'hardware')]
    [string]$Mode = 'serve',
    [string]$BackupPath,
    [string]$RestorePath,
    [switch]$OwnerSetup
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$python = if ($env:INDUS_PYTHON) { $env:INDUS_PYTHON } else { Join-Path $root '.venv/Scripts/python.exe' }
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Portable Python is missing. Install the pinned project environment or set INDUS_PYTHON.'
}
if (-not $HomePath) { $HomePath = if ($env:INDUS_HOME) { $env:INDUS_HOME } else { $root } }
& $python -c "import sys; assert sys.version_info[:2] == (3, 12); import fastapi, httpx, pydantic, uvicorn, indus"
if ($LASTEXITCODE -ne 0) { throw 'Verify Python 3.12 and install the pinned INDUS dependencies.' }
$indusArgs = @('-m', 'indus', '--home', $HomePath, $Mode)
if ($BackupPath) { $indusArgs += @('--backup-to', $BackupPath) }
if ($RestorePath) { $indusArgs += @('--backup-from', $RestorePath) }
if ($OwnerSetup) { $indusArgs += '--owner-setup' }
& $python @indusArgs
exit $LASTEXITCODE
