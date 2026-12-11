@echo off
setlocal
cd /d "%~dp0..\.."
echo INDUS independent engineer launcher
echo Pass arguments after this script, e.g.:
echo   indus-engineer.cmd --owner-auth --objective "..." --template PATH --base-url http://127.0.0.1:8080/v1 --model MODEL
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "scripts\cursor\independent_engineer.py" engineer %*
) else (
  python "scripts\cursor\independent_engineer.py" engineer %*
)
exit /b %ERRORLEVEL%
