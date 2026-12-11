param([switch]$Qwen)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $repo '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Prepare the pinned INDUS Python environment first.' }
$arguments = @((Join-Path $PSScriptRoot 'verify_live_inference.py'))
if ($Qwen) { $arguments += '--qwen' }
& $python @arguments
exit $LASTEXITCODE
