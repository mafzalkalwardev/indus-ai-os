@echo off
REM Locates portable Python without requiring a system install.
REM Prefer: %INDUS_PYTHON%, %INDUS_SSD_ROOT%\toolchains\python\python.exe, app\.venv, then fail.

if defined INDUS_PYTHON if exist "%INDUS_PYTHON%" (
  set "INDUS_RESOLVED_PYTHON=%INDUS_PYTHON%"
  exit /b 0
)

if defined INDUS_SSD_ROOT if exist "%INDUS_SSD_ROOT%\toolchains\python\python.exe" (
  set "INDUS_RESOLVED_PYTHON=%INDUS_SSD_ROOT%\toolchains\python\python.exe"
  exit /b 0
)

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..\..") do set "SSD_GUESS=%%~fI"
if exist "%SSD_GUESS%\toolchains\python\python.exe" (
  set "INDUS_SSD_ROOT=%SSD_GUESS%"
  set "INDUS_RESOLVED_PYTHON=%SSD_GUESS%\toolchains\python\python.exe"
  exit /b 0
)

if defined INDUS_ROOT if exist "%INDUS_ROOT%\.venv\Scripts\python.exe" (
  set "INDUS_RESOLVED_PYTHON=%INDUS_ROOT%\.venv\Scripts\python.exe"
  exit /b 0
)

if exist "%SSD_GUESS%\app\.venv\Scripts\python.exe" (
  set "INDUS_ROOT=%SSD_GUESS%\app"
  set "INDUS_RESOLVED_PYTHON=%SSD_GUESS%\app\.venv\Scripts\python.exe"
  exit /b 0
)

echo Portable Python not found. Place CPython 3.12 at toolchains\python\python.exe or set INDUS_PYTHON. 1>&2
exit /b 1
