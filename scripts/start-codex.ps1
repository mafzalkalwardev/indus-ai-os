$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Get-Command codex -ErrorAction SilentlyContinue)) { throw 'Install Codex CLI first; see README.md.' }
$prompt = Get-Content prompts/START.md -Raw
& codex $prompt
