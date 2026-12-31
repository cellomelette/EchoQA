@echo off
cd /d "%~dp0"
python -m echoqa demo
if errorlevel 1 (
  pause
  exit /b 1
)
start "" "artifacts\index.html"
