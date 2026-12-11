@echo off
setlocal EnableExtensions
set "SCRIPT_DIR=%~dp0"
call "%SCRIPT_DIR%resolve-python.cmd" || exit /b 1
if not defined INDUS_SSD_ROOT (
  for %%I in ("%SCRIPT_DIR%..\..") do set "INDUS_SSD_ROOT=%%~fI"
)
if not defined INDUS_ROOT set "INDUS_ROOT=%INDUS_SSD_ROOT%\app"
set "PYTHONPATH=%INDUS_ROOT%\backend;%INDUS_ROOT%"

echo INDUS Compute Mesh portable worker (loopback/demo unless master configured)
"%INDUS_RESOLVED_PYTHON%" -m worker.indus_worker --demo --state-dir "%INDUS_SSD_ROOT%\data\worker" --name "%COMPUTERNAME%-worker"
exit /b %ERRORLEVEL%
