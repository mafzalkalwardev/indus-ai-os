@echo off
setlocal EnableExtensions
set "SCRIPT_DIR=%~dp0"
call "%SCRIPT_DIR%resolve-python.cmd" || exit /b 1

if not defined INDUS_SSD_ROOT (
  for %%I in ("%SCRIPT_DIR%..\..") do set "INDUS_SSD_ROOT=%%~fI"
)
if not defined INDUS_ROOT set "INDUS_ROOT=%INDUS_SSD_ROOT%\app"
set "PYTHONPATH=%INDUS_ROOT%\backend;%INDUS_ROOT%"
set "INDUS_PRODUCTION=1"

echo INDUS independent engineering launcher (live inference required)
echo Fixture agents are rejected. Codex/Cursor IDE are not required.
echo.
echo Example:
echo   indus-engineer.cmd --owner-auth --require-live --objective "..." --template benchmarks\se\projects\se01_python_function --base-url http://127.0.0.1:8080/v1 --model qwen2.5-7b-instruct-q4

"%INDUS_RESOLVED_PYTHON%" "%INDUS_ROOT%\scripts\cursor\independent_engineer.py" engineer --require-live %*
exit /b %ERRORLEVEL%
