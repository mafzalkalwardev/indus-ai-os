@echo off
setlocal EnableExtensions
set "SCRIPT_DIR=%~dp0"
call "%SCRIPT_DIR%resolve-python.cmd" || exit /b 1
if not defined INDUS_SSD_ROOT (
  for %%I in ("%SCRIPT_DIR%..\..") do set "INDUS_SSD_ROOT=%%~fI"
)
if not defined INDUS_ROOT set "INDUS_ROOT=%INDUS_SSD_ROOT%\app"
set "PYTHONPATH=%INDUS_ROOT%\backend;%INDUS_ROOT%"

echo Marking running engineering sessions interrupted...
"%INDUS_RESOLVED_PYTHON%" "%INDUS_ROOT%\scripts\cursor\independent_engineer.py" recover --mark-interrupted --reason safe_shutdown --store "%INDUS_SSD_ROOT%\data\recovery\recovery.json"
echo Stop llama-server windows manually if running.
echo Optional encrypted backup: use indus backup-encrypted with owner passphrase.
exit /b %ERRORLEVEL%
