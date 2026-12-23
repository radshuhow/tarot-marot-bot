@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || goto fail
)
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements.lock || goto fail
if not exist web\dist\index.html (
  call npm --prefix web ci --no-fund --no-audit || goto fail
  call npm --prefix web run build || goto fail
)
.venv\Scripts\python.exe run_no_db.py --demo %* || goto fail
exit /b 0
:fail
echo Could not start the demo. Check Python 3.12/3.13 and Node 24.
pause
exit /b 1
