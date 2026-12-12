@echo off
cd /d "%~dp0"
py -3.11 -c "import sys" >nul 2>nul
if errorlevel 1 (
  echo Python 3.11 is required. Install it from https://www.python.org/downloads/
  pause
  exit /b 1
)
py -3.11 bootstrap.py
