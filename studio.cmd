@echo off
cd /d "%~dp0"
python -m echoqa.studio --open
if errorlevel 1 pause
