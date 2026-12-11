@echo off
setlocal EnableExtensions
set "SCRIPT_DIR=%~dp0"
call "%SCRIPT_DIR%resolve-python.cmd" || exit /b 1

if not defined INDUS_SSD_ROOT (
  for %%I in ("%SCRIPT_DIR%..\..") do set "INDUS_SSD_ROOT=%%~fI"
)
if not defined INDUS_ROOT set "INDUS_ROOT=%INDUS_SSD_ROOT%\app"
set "PYTHONPATH=%INDUS_ROOT%\backend;%INDUS_ROOT%"

echo INDUS diagnostic launcher
echo SSD=%INDUS_SSD_ROOT%
echo APP=%INDUS_ROOT%
echo PYTHON=%INDUS_RESOLVED_PYTHON%

"%INDUS_RESOLVED_PYTHON%" "%INDUS_ROOT%\scripts\cursor\independent_engineer.py" diagnose --full --ssd-root "%INDUS_SSD_ROOT%"
exit /b %ERRORLEVEL%
