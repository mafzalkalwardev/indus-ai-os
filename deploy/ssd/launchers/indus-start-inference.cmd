@echo off
setlocal EnableExtensions
set "SCRIPT_DIR=%~dp0"
if not defined INDUS_SSD_ROOT (
  for %%I in ("%SCRIPT_DIR%..\..") do set "INDUS_SSD_ROOT=%%~fI"
)

set "CUDA_SERVER=%INDUS_SSD_ROOT%\toolchains\llama-cpp-cuda\llama-server.exe"
set "CPU_SERVER=%INDUS_SSD_ROOT%\toolchains\llama-cpp-cpu\llama-server.exe"
set "MODEL=%~1"
if "%MODEL%"=="" set "MODEL=%INDUS_SSD_ROOT%\models\coding\*.gguf"

if exist "%CUDA_SERVER%" (
  echo Starting CUDA llama-server on 127.0.0.1:8080
  "%CUDA_SERVER%" -m %MODEL% --host 127.0.0.1 --port 8080 -ngl 99
  exit /b %ERRORLEVEL%
)

if exist "%CPU_SERVER%" (
  echo CUDA server missing — starting CPU llama-server fallback
  "%CPU_SERVER%" -m %MODEL% --host 127.0.0.1 --port 8080 -ngl 0
  exit /b %ERRORLEVEL%
)

echo No llama-server.exe found under toolchains\llama-cpp-cuda or llama-cpp-cpu. 1>&2
echo Acquire binaries via scripts\cursor\acquire_artifacts.py after owner approval. 1>&2
exit /b 1
