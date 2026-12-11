@echo off
setlocal EnableExtensions
REM Owner command: verify acquired artifacts against ARTIFACT_MANIFEST checksums.
set "SCRIPT_DIR=%~dp0"
call "%SCRIPT_DIR%resolve-python.cmd" || exit /b 1

if not defined INDUS_SSD_ROOT (
  echo Set INDUS_SSD_ROOT to the external SSD INDUS root before verify.
  exit /b 2
)
if not defined INDUS_ROOT set "INDUS_ROOT=%INDUS_SSD_ROOT%\app"
if not exist "%INDUS_ROOT%\scripts\cursor\acquire_artifacts.py" (
  for %%I in ("%SCRIPT_DIR%..\..\..") do set "INDUS_ROOT=%%~fI"
)

set "PYTHONPATH=%INDUS_ROOT%\backend;%INDUS_ROOT%"
if "%~1"=="" (
  "%INDUS_RESOLVED_PYTHON%" "%INDUS_ROOT%\scripts\cursor\acquire_artifacts.py" verify --ssd-root "%INDUS_SSD_ROOT%" --profile HOST_B
) else (
  "%INDUS_RESOLVED_PYTHON%" "%INDUS_ROOT%\scripts\cursor\acquire_artifacts.py" verify --ssd-root "%INDUS_SSD_ROOT%" %*
)
exit /b %ERRORLEVEL%
