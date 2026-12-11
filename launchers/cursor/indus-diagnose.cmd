@echo off
setlocal
cd /d "%~dp0..\.."
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "scripts\cursor\independent_engineer.py" diagnose
) else (
  python "scripts\cursor\independent_engineer.py" diagnose
)
exit /b %ERRORLEVEL%
