@echo off
setlocal EnableExtensions
REM Owner command: plan or acquire an approved artifact profile to an external SSD.
REM Never downloads unless --approve-profile and --i-understand-storage are passed.
set "SCRIPT_DIR=%~dp0"
call "%SCRIPT_DIR%resolve-python.cmd" || exit /b 1

if not defined INDUS_ROOT (
  for %%I in ("%SCRIPT_DIR%..\..\app") do set "INDUS_ROOT=%%~fI"
)
if not exist "%INDUS_ROOT%\scripts\cursor\acquire_artifacts.py" (
  for %%I in ("%SCRIPT_DIR%..\..\..") do set "INDUS_ROOT=%%~fI"
)

set "PYTHONPATH=%INDUS_ROOT%\backend;%INDUS_ROOT%"
"%INDUS_RESOLVED_PYTHON%" "%INDUS_ROOT%\scripts\cursor\acquire_artifacts.py" %*
exit /b %ERRORLEVEL%
