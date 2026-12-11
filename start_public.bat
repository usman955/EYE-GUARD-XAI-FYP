@echo off
cd /d "%~dp0backend"
rem Use the Python that has the server packages: 3.14 first, then the default one.
set "PY="
py -3.14 -c "import uvicorn, torch" >nul 2>&1 && set "PY=py -3.14"
if not defined PY python -c "import uvicorn, torch" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo The server packages were not found. Install them once with:
  echo     py -3.14 -m pip install -r requirements.txt
  pause
  exit /b 1
)
%PY% public.py %*
pause
