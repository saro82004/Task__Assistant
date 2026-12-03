@echo off
cd /d "%~dp0"
echo Starting Daybook...
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.9 or newer and try again.
  pause
  exit /b 1
)
start "Daybook browser" http://127.0.0.1:8000
python app.py
pause
