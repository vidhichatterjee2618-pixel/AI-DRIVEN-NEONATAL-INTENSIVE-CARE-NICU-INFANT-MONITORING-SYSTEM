@echo off
REM NICU Infant Monitor - one-click launcher (Windows)
REM Academic prototype, NOT a medical device.
setlocal
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
  echo [error] Python not found on PATH. Install Python 3.10+ and retry.
  pause
  exit /b 1
)

python run.py %*
if errorlevel 1 pause
endlocal